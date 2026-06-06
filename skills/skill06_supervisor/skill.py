"""
Skill 06 — Supervisão Final e Explicação  (hvac-supervisor-explanation-skill)

STATUS: SAFETY-CRITICAL — regras de bloqueio implementadas; explicação textual em
versão objetiva (será enriquecida na próxima iteração, opcionalmente com LLM).

Consolida todos os resultados, aplica as restrições finais, transforma a
recomendação em comando supervisório SEGURO e gera explicação rastreável.
Em qualquer dúvida, BLOQUEIA (modo seguro). É a única Skill que monta o
`ComandoSupervisorio`, mas mesmo assim quem escreve no PLC é o Orquestrador.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from common.config import Config, CONFIG_PADRAO
from common.reason_codes import ReasonCode, descrever
from common.schemas import (
    Acao,
    ComandoSupervisorio,
    ContextoOutput,
    EficienciaResumo,
    EstadoOperacional,
    FDDOutput,
    OcupacaoOutput,
    OcupacaoResumo,
    OtimizacaoOutput,
    PredicaoOutput,
    PrevisoesResumo,
    RestricoesResumo,
    SaidaFinal,
    Severidade,
)
from common.skill_base import Skill

_ESTADO_INT = {"S0": 0, "S1": 1, "S2": 2, "S3": 3}


class RestricoesPLC(BaseModel):
    """Restrições/permissões reportadas pelo PLC ao Orquestrador."""
    AUTO: bool = True
    PERMISSAO_GERAL: bool = True
    ALARME_CRITICO: bool = False
    sensores_validos: bool = True
    watchdog_ok: bool = True
    tempo_minimo_ok: bool = True          # PLC já validou tempos mínimos da troca
    recomendacao_vencida: bool = False


class SupervisaoInput(BaseModel):
    contexto: ContextoOutput
    ocupacao: OcupacaoOutput
    previsoes: PredicaoOutput
    diagnosticos: FDDOutput
    otimizacao: OtimizacaoOutput
    restricoes_plc: RestricoesPLC = Field(default_factory=RestricoesPLC)


class SupervisorSkill(Skill[SupervisaoInput, SaidaFinal]):
    nome = "hvac-supervisor-explanation-skill"
    versao = "0.2.0"

    def __init__(self, config: Config = CONFIG_PADRAO):
        self.cfg = config

    # ----------------------------------------------------------------- #
    def _confianca_consolidada(self, x: SupervisaoInput) -> float:
        # Combinação conservadora: média ponderada limitada pelo elo mais fraco.
        cs = [
            x.previsoes.confianca_modelo,
            x.ocupacao.confianca_ocupacao,
            x.otimizacao.confianca_otimizacao,
        ]
        media = sum(cs) / len(cs)
        elo_fraco = min(cs)
        return round(0.5 * media + 0.5 * elo_fraco, 3)

    def _avaliar_bloqueios(self, x: SupervisaoInput, confianca: float) -> tuple[bool, int, List[str]]:
        """Retorna (pode_atuar, block_reason, motivos)."""
        r = x.restricoes_plc
        motivos: List[str] = []
        block = 0

        def bloquear(code: ReasonCode):
            nonlocal block
            if block == 0:
                block = int(code)
            motivos.append(descrever(int(code)))

        if r.ALARME_CRITICO:
            bloquear(ReasonCode.BLOQUEIO_ALARME_CRITICO)
        if not r.AUTO:
            bloquear(ReasonCode.BLOQUEIO_AUTO_DESLIGADO)
        if not r.PERMISSAO_GERAL:
            bloquear(ReasonCode.BLOQUEIO_PERMISSAO_GERAL)
        if not r.sensores_validos or not x.contexto.dados_validos:
            bloquear(ReasonCode.BLOQUEIO_SENSOR_INVALIDO)
        if not r.watchdog_ok:
            bloquear(ReasonCode.BLOQUEIO_WATCHDOG_EXPIRADO)
        if r.recomendacao_vencida:
            bloquear(ReasonCode.BLOQUEIO_RECOMENDACAO_VENCIDA)
        if not r.tempo_minimo_ok:
            bloquear(ReasonCode.BLOQUEIO_TEMPO_MINIMO)
        if confianca < self.cfg.confianca.geral:
            bloquear(ReasonCode.BLOQUEIO_BAIXA_CONFIANCA)

        # Diagnóstico elétrico crítico na máquina recomendada.
        if self._diag_eletrico_critico_no_recomendado(x):
            bloquear(ReasonCode.BLOQUEIO_DIAG_ELETRICO_CRITICO)

        if x.otimizacao.acao == Acao.BLOQUEAR_RECOMENDACAO:
            bloquear(ReasonCode.BLOQUEIO_DIAG_ELETRICO_CRITICO)

        return (block == 0, block, motivos)

    def _diag_eletrico_critico_no_recomendado(self, x: SupervisaoInput) -> bool:
        from common.config import ESTADO_PARA_RELES
        cod_c1 = {"F05", "F06", "F09", "F11"}
        cod_c2 = {"F07", "F08", "F10", "F12"}
        c1_on, c2_on = ESTADO_PARA_RELES[x.otimizacao.estado_recomendado.value]
        for d in x.diagnosticos.diagnosticos:
            grave = d.bloqueia_atuacao or d.severidade == Severidade.CRITICO
            if not grave:
                continue
            if d.codigo in cod_c1 and c1_on:
                return True
            if d.codigo in cod_c2 and c2_on:
                return True
        return False

    def _reason_code_recomendacao(self, x: SupervisaoInput) -> int:
        # A Skill 05 já calcula o reason mais específico; usa-o quando disponível.
        if x.otimizacao.reason_code_sugerido is not None:
            return x.otimizacao.reason_code_sugerido
        acao = x.otimizacao.acao
        rec = x.otimizacao.estado_recomendado.value
        if acao == Acao.MANTER_ESTADO:
            return int(ReasonCode.MANTER_BAIXO_GANHO)
        if acao == Acao.REDUZIR_CAPACIDADE:
            return int(ReasonCode.REDUZIR_RISCO_OVERSHOOT)
        return {
            "S1": int(ReasonCode.S1_CARGA_LEVE),
            "S2": int(ReasonCode.S2_CARGA_MEDIA),
            "S3": int(ReasonCode.S3_RECUPERACAO_TERMICA),
            "S0": int(ReasonCode.REDUZIR_ECONOMIA),
        }.get(rec, int(ReasonCode.MANTER_ESTABILIDADE))

    # ----------------------------------------------------------------- #
    def run(self, entrada: SupervisaoInput) -> SaidaFinal:
        ctx = entrada.contexto
        confianca = self._confianca_consolidada(entrada)
        pode_atuar, block_reason, motivos_bloqueio = self._avaliar_bloqueios(entrada, confianca)

        estado_atual = ctx.estado_atual
        if pode_atuar:
            estado_rec = entrada.otimizacao.estado_recomendado
            acao = entrada.otimizacao.acao
            reason = self._reason_code_recomendacao(entrada)
        else:
            # Modo seguro: recomenda manter o estado atual, sem habilitar atuação.
            estado_rec = estado_atual
            acao = Acao.BLOQUEAR_RECOMENDACAO
            reason = block_reason

        prev_atual = entrada.previsoes.previsoes_por_estado.get(
            estado_rec.value, entrada.previsoes.previsoes_por_estado.get("S0")
        )
        previsoes_resumo = PrevisoesResumo(
            TRet_5min=prev_atual.TRet_5min, TRet_10min=prev_atual.TRet_10min,
            TRet_15min=prev_atual.TRet_15min, TRet_30min=prev_atual.TRet_30min,
            P_total_15min_kW=prev_atual.P_total_15min_kW,
            energia_30min_kWh=prev_atual.energia_30min_kWh,
            tempo_para_SP_min=prev_atual.tempo_para_SP_min,
            risco_overshoot=prev_atual.risco_overshoot,
            risco_saturacao=prev_atual.risco_saturacao,
        ) if prev_atual else PrevisoesResumo()

        f = ctx.features
        ot = entrada.otimizacao
        # Bandas/offsets só são aplicados quando há atuação liberada.
        comando = ComandoSupervisorio(
            AI_ENABLE=pode_atuar,
            AI_REC_STATE=_ESTADO_INT[estado_rec.value],
            AI_SP_OFFSET=ot.sp_offset if pode_atuar else 0.0,
            AI_BANDA_C1=ot.banda_C1 if pode_atuar else 0.0,
            AI_BANDA_C2=ot.banda_C2 if pode_atuar else 0.0,
            AI_C2_ENTRY_OFFSET=ot.c2_entry_offset if pode_atuar else 0.0,
            AI_CONFIDENCE=confianca,
            AI_REASON_CODE=reason,
            AI_VALID_UNTIL_SEC=self.cfg.temporizacao.validade_recomendacao_s if pode_atuar else 0,
            AI_BLOCK_REASON=block_reason,
            AI_DIAG_CODE=self._principal_diag_code(entrada),
            AI_HEALTH_SCORE=entrada.diagnosticos.health_score,
        )

        explicacao = self._explicar(
            entrada, pode_atuar, estado_atual, estado_rec, acao, reason,
            block_reason, confianca, motivos_bloqueio
        )

        return SaidaFinal(
            timestamp=ctx.timestamp,
            sala_id=ctx.sala_id,
            estado_atual=estado_atual,
            estado_recomendado=estado_rec,
            acao=acao,
            pode_atuar=pode_atuar,
            confianca=confianca,
            horizonte_decisao_min=self.cfg.conforto.horizonte_decisao_min,
            previsoes=previsoes_resumo,
            ocupacao=OcupacaoResumo(
                N_pessoas_estimado=entrada.ocupacao.N_pessoas_estimado,
                taxa_ocupacao=entrada.ocupacao.taxa_ocupacao,
                confianca_ocupacao=entrada.ocupacao.confianca_ocupacao,
                fonte_estimativa=entrada.ocupacao.fonte_estimativa,
            ),
            eficiencia=EficienciaResumo(
                DeltaT=f.DeltaT, P_total_kW=f.P_total_kW,
                Indice_Efic=f.Indice_Efic or 0.0,
                Indice_Efic_vs_historico_pct=0.0,  # requer baselines (próxima iteração)
            ),
            diagnosticos=entrada.diagnosticos.diagnosticos,
            restricoes=RestricoesResumo(
                tempo_minimo_ok=entrada.restricoes_plc.tempo_minimo_ok,
                sem_alarme_critico=not entrada.restricoes_plc.ALARME_CRITICO,
                sensores_validos=entrada.restricoes_plc.sensores_validos and ctx.dados_validos,
                watchdog_ok=entrada.restricoes_plc.watchdog_ok,
                motivos_bloqueio=motivos_bloqueio,
            ),
            comando_supervisorio=comando,
            explicacao=explicacao,
        )

    def _principal_diag_code(self, x: SupervisaoInput) -> int:
        if not x.diagnosticos.diagnosticos:
            return 0
        d = x.diagnosticos.diagnosticos[0]
        try:
            return int(d.codigo.lstrip("F"))
        except ValueError:
            return 0

    def _explicar(self, x, pode_atuar, atual, rec, acao, reason, block, conf, motivos) -> str:
        ocup = x.ocupacao
        partes = [
            f"Estado atual: {atual.value}.",
            f"Ocupacao estimada: {ocup.N_pessoas_estimado} pessoas "
            f"({ocup.taxa_ocupacao*100:.0f}%, fonte={ocup.fonte_estimativa.value}, "
            f"conf={ocup.confianca_ocupacao:.2f}).",
        ]
        p = x.previsoes.previsoes_por_estado.get(rec.value)
        if p:
            partes.append(
                f"Previsao TRet ({rec.value}): 5min={p.TRet_5min:.1f} | "
                f"15min={p.TRet_15min:.1f} | 30min={p.TRet_30min:.1f} | 60min={p.TRet_60min:.1f} °C; "
                f"risco_overshoot={p.risco_overshoot:.2f}, risco_saturacao={p.risco_saturacao:.2f}."
            )
        if x.diagnosticos.diagnostico_principal:
            partes.append(f"Diagnostico principal: {x.diagnosticos.diagnostico_principal} "
                          f"(health={x.diagnosticos.health_score}).")
        if pode_atuar:
            partes.append(
                f"Recomendacao: {acao.value} -> {rec.value} "
                f"(reason {reason}: {descrever(reason)}); confianca {conf:.2f}."
            )
        else:
            partes.append(
                f"BLOQUEADO (modo seguro). Motivo {block}: {descrever(block)}. "
                f"Detalhes: {', '.join(motivos)}. Mantem controle base do PLC."
            )
        return " ".join(partes)
