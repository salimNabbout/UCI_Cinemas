"""
Agente Orquestrador  (hvac-agentic-orchestrator)

Coordena as 6 Skills, controla o fluxo, valida respostas intermediárias,
consolida diagnósticos e — ÚNICO componente autorizado a isso — emite a
recomendação supervisória ao PLC. NUNCA comanda saídas físicas.

Regras transversais aplicadas (defesa em profundidade):
- Skill 01 reprovou dados ⇒ bloqueio imediato (modo seguro).
- Qualquer Skill com erro crítico ⇒ bloqueio/degradação para modo seguro.
- Segurança vence economia; conforto vence economia.
- Diagnóstico elétrico crítico ⇒ não aumentar capacidade na máquina afetada.
- Baixa confiança ⇒ manter controle base do PLC.
- Ganho pequeno de troca ⇒ manter estado (anti-ciclagem).
- Recomendação sempre tem validade (AI_VALID_UNTIL_SEC) e reason code.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from common.config import CONFIG_PADRAO, ESTADO_PARA_RELES, Config
from common.history import Baselines, JanelaHistorica
from common.reason_codes import ReasonCode, descrever
from persistence import Historiador, NullHistoriador
from common.schemas import (
    Acao,
    ComandoSupervisorio,
    ContextoOutput,
    EstadoOperacional,
    FDDOutput,
    LeituraBruta,
    OcupacaoOutput,
    PredicaoOutput,
    RestricoesResumo,
    SaidaFinal,
)
from skills.skill01_data_context import DataContextSkill
from skills.skill02_occupancy import OccupancySkill, OcupacaoInput
from skills.skill03_prediction import PredictionSkill, PredicaoInput
from skills.skill04_fdd import FDDSkill, FDDInput
from skills.skill05_optimization import OptimizationSkill, OtimizacaoInput
from skills.skill06_supervisor import SupervisorSkill, SupervisaoInput, RestricoesPLC

log = logging.getLogger("hvac.orchestrator")
_ESTADO_INT = {"S0": 0, "S1": 1, "S2": 2, "S3": 3}


class Orquestrador:
    nome = "hvac-agentic-orchestrator"
    versao = "0.2.0"

    def __init__(self, config: Config = CONFIG_PADRAO, plc=None, preditor_ml=None,
                 historiador: Historiador | None = None):
        self.cfg = config
        self.plc = plc
        self.historiador = historiador or NullHistoriador()
        self._heartbeat = 0          # contador de vida p/ watchdog do PLC
        self.skill01 = DataContextSkill(config)
        self.skill02 = OccupancySkill(config)
        self.skill03 = PredictionSkill(config, preditor_ml=preditor_ml)
        self.skill04 = FDDSkill(config)
        self.skill05 = OptimizationSkill(config)
        self.skill06 = SupervisorSkill(config)

    # ================================================================= #
    # Ciclo principal (executar a cada 60 s)
    # ================================================================= #
    def executar_ciclo(
        self,
        leitura: LeituraBruta,
        restricoes_plc: Optional[RestricoesPLC] = None,
        ocupacao_input: Optional[OcupacaoInput] = None,
        historico: Optional[JanelaHistorica] = None,
        baselines: Optional[Baselines] = None,
        indice_efic_dia: Optional[float] = None,
    ) -> SaidaFinal:
        restricoes_plc = restricoes_plc or RestricoesPLC(
            AUTO=leitura.AUTO,
            PERMISSAO_GERAL=leitura.PERMISSAO_GERAL,
            ALARME_CRITICO=leitura.ALARME_CRITICO,
        )
        # Heartbeat (watchdog): incrementa a cada ciclo, mesmo em bloqueio.
        self._heartbeat = (self._heartbeat + 1) % 65536

        # --- Skill 01: Aquisição e Contexto ---
        try:
            contexto = self.skill01.run(leitura)
        except Exception as e:  # falha dura na aquisição
            log.exception("Skill01 falhou")
            return self._bloqueio_minimo(leitura, ReasonCode.BLOQUEIO_ERRO_INTERNO_SKILL,
                                         [f"erro_skill01: {e}"])

        # Gate 1: dados inválidos ⇒ bloqueio imediato.
        if not contexto.dados_validos:
            return self._bloqueio_contexto(
                contexto, ReasonCode.BLOQUEIO_DADOS_INVALIDOS, contexto.bloqueios
            )
        # Gate de permissões/alarme já visíveis no contexto.
        if leitura.ALARME_CRITICO:
            return self._bloqueio_contexto(contexto, ReasonCode.BLOQUEIO_ALARME_CRITICO,
                                           ["alarme_critico"])
        if not leitura.AUTO:
            return self._bloqueio_contexto(contexto, ReasonCode.BLOQUEIO_AUTO_DESLIGADO,
                                           ["auto_desligado"])
        if not leitura.PERMISSAO_GERAL:
            return self._bloqueio_contexto(contexto, ReasonCode.BLOQUEIO_PERMISSAO_GERAL,
                                           ["permissao_geral_negada"])

        # Janela histórica (para FDD F03/F04) vinda do historiador, se não fornecida.
        if historico is None:
            try:
                historico = self.historiador.janela_recente(
                    contexto.sala_id, 15.0, contexto.timestamp)
            except Exception:
                historico = JanelaHistorica()

        # --- Skill 02: Ocupação ---
        ocup_in = ocupacao_input or self._montar_ocupacao_input(leitura, contexto)
        ocupacao = self._executar_seguro(
            self.skill02.run, ocup_in, OcupacaoOutput, "skill02"
        )

        # --- Skill 03: Predição multi-horizonte ---
        pred_in = PredicaoInput(
            sala_id=contexto.sala_id, timestamp=contexto.timestamp,
            estado_atual=contexto.estado_atual, features=contexto.features,
            ocupacao=ocupacao, TExt=leitura.TExt, TRet=leitura.TRet,
            SP=leitura.SP, UR=leitura.UR,
        )
        previsoes = self._executar_seguro(
            self.skill03.run, pred_in, PredicaoOutput, "skill03"
        )

        # --- Skill 04: FDD ---
        prev_atual = previsoes.previsoes_por_estado.get(contexto.estado_atual.value)
        fdd_in = FDDInput(
            sala_id=contexto.sala_id, timestamp=contexto.timestamp,
            estado_atual=contexto.estado_atual, features=contexto.features,
            ocupacao=ocupacao, C1_ON=leitura.C1_ON, C2_ON=leitura.C2_ON,
            TExt=leitura.TExt, UR=leitura.UR, TRet=leitura.TRet, SP=leitura.SP,
            tempo_C1_ligada_s=leitura.tempo_C1_ligada_s or 0.0,
            tempo_C2_ligada_s=leitura.tempo_C2_ligada_s or 0.0,
            partidas_C1_h=leitura.partidas_C1_h or 0,
            partidas_C2_h=leitura.partidas_C2_h or 0,
            transicoes_estado_h=leitura.transicoes_estado_h or 0,
            historico=historico or JanelaHistorica(),
            baselines=baselines,
            indice_efic_dia=indice_efic_dia,
            tempo_para_SP_atual_min=(prev_atual.tempo_para_SP_min if prev_atual else None),
        )
        diagnosticos = self._executar_seguro(
            self.skill04.run, fdd_in, FDDOutput, "skill04"
        )

        # --- Skill 05: Otimização ---
        opt_in = OtimizacaoInput(
            estado_atual=contexto.estado_atual, previsoes=previsoes,
            diagnosticos=diagnosticos.diagnosticos, features=contexto.features,
            ocupacao=ocupacao, SP=leitura.SP, UR=leitura.UR, TExt=leitura.TExt,
        )
        otimizacao = self.skill05.run(opt_in)  # otimização determinística

        # Pré-checagem de tempos mínimos para a transição recomendada (PLC é a autoridade).
        restricoes_plc.tempo_minimo_ok = restricoes_plc.tempo_minimo_ok and \
            self._tempo_minimo_ok(contexto.estado_atual, otimizacao.estado_recomendado, leitura)

        # --- Skill 06: Supervisão e explicação (safety-critical) ---
        sup_in = SupervisaoInput(
            contexto=contexto, ocupacao=ocupacao, previsoes=previsoes,
            diagnosticos=diagnosticos, otimizacao=otimizacao,
            restricoes_plc=restricoes_plc,
        )
        saida = self.skill06.run(sup_in)

        # --- Validação final + defesa em profundidade ---
        saida = self._validar_e_endurecer(saida, leitura, restricoes_plc)

        # --- Emissão ao PLC (única autorizada) + auditoria ---
        saida.comando_supervisorio.AI_HEARTBEAT = self._heartbeat
        if self.plc is not None:
            self.plc.escrever_recomendacao(saida.comando_supervisorio)
        self._registrar(saida)
        self._historizar(leitura, saida, contexto, ocupacao, diagnosticos)
        return saida

    # ================================================================= #
    # Auxiliares
    # ================================================================= #
    def _montar_ocupacao_input(self, leitura: LeituraBruta,
                               contexto: ContextoOutput) -> OcupacaoInput:
        return OcupacaoInput(
            sala_id=contexto.sala_id, timestamp=contexto.timestamp,
            TRet=leitura.TRet, UR=leitura.UR,
            Taxa_TRet=contexto.features.Taxa_TRet,
            Taxa_UR=contexto.features.Taxa_UR,
        )

    def _executar_seguro(self, fn, entrada, _tipo_saida, nome):
        """Executa uma Skill capturando exceções (degradação para modo seguro)."""
        try:
            return fn(entrada)
        except Exception as e:
            log.exception("%s falhou; degradando para modo seguro", nome)
            # devolve uma instância default válida do tipo de saída
            return _tipo_saida()

    def _tempo_minimo_ok(self, atual: EstadoOperacional, rec: EstadoOperacional,
                         leitura: LeituraBruta) -> bool:
        if atual == rec:
            return True
        t = self.cfg.tempos_minimos
        c1_a, c2_a = ESTADO_PARA_RELES[atual.value]
        c1_n, c2_n = ESTADO_PARA_RELES[rec.value]

        def ok_transicao(liga: bool, desliga: bool, t_lig, t_deslig,
                         min_lig: int, min_deslig: int) -> bool:
            # Ao DESLIGAR uma máquina, ela precisa ter cumprido tempo mínimo ligada.
            if desliga and t_lig is not None and t_lig < min_lig:
                return False
            # Ao LIGAR uma máquina, ela precisa ter cumprido tempo mínimo desligada.
            if liga and t_deslig is not None and t_deslig < min_deslig:
                return False
            return True

        ok_c1 = ok_transicao(
            liga=(not c1_a and c1_n), desliga=(c1_a and not c1_n),
            t_lig=leitura.tempo_C1_ligada_s, t_deslig=leitura.tempo_C1_desligada_s,
            min_lig=t.C1_ligada_min_s, min_deslig=t.C1_desligada_min_s,
        )
        ok_c2 = ok_transicao(
            liga=(not c2_a and c2_n), desliga=(c2_a and not c2_n),
            t_lig=leitura.tempo_C2_ligada_s, t_deslig=leitura.tempo_C2_desligada_s,
            min_lig=t.C2_ligada_min_s, min_deslig=t.C2_desligada_min_s,
        )
        return ok_c1 and ok_c2

    def _validar_e_endurecer(self, saida: SaidaFinal, leitura: LeituraBruta,
                             restricoes: RestricoesPLC) -> SaidaFinal:
        """Defesa em profundidade: revalida schema e força modo seguro se necessário."""
        # Revalidação de schema (lança se inconsistente — bug de programação).
        SaidaFinal.model_validate(saida.model_dump())

        # Hard-stops independentes da Skill 06 (nunca atuar nessas condições).
        hard = []
        if leitura.ALARME_CRITICO:
            hard.append(("alarme_critico", ReasonCode.BLOQUEIO_ALARME_CRITICO))
        if not restricoes.tempo_minimo_ok:
            hard.append(("tempo_minimo", ReasonCode.BLOQUEIO_TEMPO_MINIMO))
        if saida.comando_supervisorio.AI_CONFIDENCE < self.cfg.confianca.geral:
            hard.append(("baixa_confianca", ReasonCode.BLOQUEIO_BAIXA_CONFIANCA))

        if saida.pode_atuar and hard:
            motivo, code = hard[0]
            log.warning("Endurecimento: forçando modo seguro (%s)", motivo)
            saida.pode_atuar = False
            saida.acao = Acao.BLOQUEAR_RECOMENDACAO
            saida.estado_recomendado = saida.estado_atual
            saida.comando_supervisorio.AI_ENABLE = False
            saida.comando_supervisorio.AI_REC_STATE = _ESTADO_INT[saida.estado_atual.value]
            saida.comando_supervisorio.AI_BLOCK_REASON = int(code)
            saida.comando_supervisorio.AI_REASON_CODE = int(code)
            saida.comando_supervisorio.AI_VALID_UNTIL_SEC = 0
            saida.restricoes.motivos_bloqueio.append(descrever(int(code)))
            saida.explicacao += f" [ORQUESTRADOR forçou modo seguro: {descrever(int(code))}]"
        return saida

    # --- construção de saídas de bloqueio ---
    def _bloqueio_contexto(self, contexto: ContextoOutput, code: ReasonCode,
                           motivos: List[str]) -> SaidaFinal:
        cmd = ComandoSupervisorio(
            AI_ENABLE=False, AI_REC_STATE=_ESTADO_INT[contexto.estado_atual.value],
            AI_CONFIDENCE=0.0, AI_REASON_CODE=int(code), AI_BLOCK_REASON=int(code),
            AI_VALID_UNTIL_SEC=0, AI_HEALTH_SCORE=100,
        )
        saida = SaidaFinal(
            timestamp=contexto.timestamp, sala_id=contexto.sala_id,
            estado_atual=contexto.estado_atual, estado_recomendado=contexto.estado_atual,
            acao=Acao.BLOQUEAR_RECOMENDACAO, pode_atuar=False, confianca=0.0,
            restricoes=RestricoesResumo(
                sem_alarme_critico=code != ReasonCode.BLOQUEIO_ALARME_CRITICO,
                sensores_validos=contexto.dados_validos,
                motivos_bloqueio=list(motivos),
            ),
            comando_supervisorio=cmd,
            explicacao=f"BLOQUEADO (modo seguro). {descrever(int(code))}. "
                       f"Detalhes: {', '.join(motivos)}.",
        )
        cmd.AI_HEARTBEAT = self._heartbeat
        if self.plc is not None:
            self.plc.escrever_recomendacao(cmd)
        self._registrar(saida)
        self._historizar_bloqueio(saida)
        return saida

    def _bloqueio_minimo(self, leitura: LeituraBruta, code: ReasonCode,
                         motivos: List[str]) -> SaidaFinal:
        estado = EstadoOperacional(
            {(False, False): "S0", (True, False): "S1",
             (False, True): "S2", (True, True): "S3"}[(leitura.C1_ON, leitura.C2_ON)]
        )
        cmd = ComandoSupervisorio(
            AI_ENABLE=False, AI_REC_STATE=_ESTADO_INT[estado.value],
            AI_REASON_CODE=int(code), AI_BLOCK_REASON=int(code), AI_VALID_UNTIL_SEC=0,
        )
        saida = SaidaFinal(
            timestamp=leitura.timestamp, sala_id=leitura.sala_id,
            estado_atual=estado, estado_recomendado=estado,
            acao=Acao.BLOQUEAR_RECOMENDACAO, pode_atuar=False, confianca=0.0,
            restricoes=RestricoesResumo(sensores_validos=False, motivos_bloqueio=list(motivos)),
            comando_supervisorio=cmd,
            explicacao=f"BLOQUEADO. {descrever(int(code))}. {', '.join(motivos)}",
        )
        cmd.AI_HEARTBEAT = self._heartbeat
        if self.plc is not None:
            self.plc.escrever_recomendacao(cmd)
        self._registrar(saida)
        self._historizar_bloqueio(saida, leitura)
        return saida

    def _historizar(self, leitura, saida, contexto=None, ocupacao=None, fdd=None) -> None:
        """Persiste leitura + decisão + agregado do minuto (à prova de falhas)."""
        try:
            self.historiador.registrar_ciclo(leitura, saida, contexto, ocupacao, fdd)
        except Exception:
            log.exception("historização falhou (ciclo continua)")

    def _historizar_bloqueio(self, saida: SaidaFinal, leitura=None) -> None:
        try:
            if leitura is not None:
                self.historiador.registrar_leitura(leitura)
            self.historiador.registrar_decisao(saida)
        except Exception:
            log.exception("historização de bloqueio falhou (ciclo continua)")

    def _registrar(self, saida: SaidaFinal) -> None:
        """Log auditável de cada decisão (substituir por persistência real)."""
        log.info(
            "[%s %s] %s->%s acao=%s pode_atuar=%s conf=%.2f reason=%d health=%d",
            saida.sala_id, saida.timestamp, saida.estado_atual.value,
            saida.estado_recomendado.value, saida.acao.value, saida.pode_atuar,
            saida.confianca, saida.comando_supervisorio.AI_REASON_CODE,
            saida.comando_supervisorio.AI_HEALTH_SCORE,
        )
