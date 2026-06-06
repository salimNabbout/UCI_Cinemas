"""
Skill 05 — Otimização de Controle  (hvac-control-optimization-skill)

Função custo (spec):
    J = w_conforto*Erro + w_energia*Energia + w_overshoot*RiscoOver
      + w_ciclagem*PenCiclagem + w_manutencao*PenManut
      + w_saturacao*RiscoSat + w_ocupacao*PenOcupacao

Decisão (precedência):
  (0) Viabilidade: estados que energizam máquina com diagnóstico elétrico crítico
      ou bloqueados pelo PLC ⇒ custo ∞.
  (1) OVERSHOOT alto ⇒ reduzir capacidade (regra 9).
  (2) SATURAÇÃO alta ⇒ aumentar capacidade (regra 10).
  (3) Regras de altitude: C1 p/ ajuste fino perto do SP (regra 3); S3 só p/
      recuperação/alta ocupação/alta carga externa/erro alto (regra 5).
  (4) Custo-mínimo com anti-ciclagem: manter estado se o ganho for pequeno (regras 1,2).

C2 ≠ C1: penalidades de ciclagem/partida maiores para C2 (capacidade ≈ 2×).
Também sugere bandas (`banda_C1/C2`, `c2_entry_offset`) e `sp_offset` (pré-resfriamento).
"""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from common.config import (
    CAPACIDADE_RELATIVA,
    Config,
    CONFIG_PADRAO,
    ESTADO_PARA_RELES,
)
from common.reason_codes import ReasonCode
from common.schemas import (
    Acao,
    Diagnostico,
    EstadoOperacional,
    FaseSessao,
    Features,
    OcupacaoOutput,
    OtimizacaoOutput,
    PredicaoOutput,
    Severidade,
)
from common.skill_base import Skill

ESTADOS = ["S0", "S1", "S2", "S3"]
COD_C1 = {"F05", "F06", "F09", "F11"}
COD_C2 = {"F07", "F08", "F10", "F12"}


class OtimizacaoInput(BaseModel):
    estado_atual: EstadoOperacional
    previsoes: PredicaoOutput
    diagnosticos: List[Diagnostico] = Field(default_factory=list)
    features: Features
    ocupacao: OcupacaoOutput
    SP: Optional[float] = None
    UR: Optional[float] = None
    TExt: Optional[float] = None
    restricoes_operacionais: dict = Field(default_factory=dict)


class OptimizationSkill(Skill[OtimizacaoInput, OtimizacaoOutput]):
    nome = "hvac-control-optimization-skill"
    versao = "1.0.0"

    def __init__(self, config: Config = CONFIG_PADRAO):
        self.cfg = config

    # ============================ viabilidade ============================ #
    def _maquinas_bloqueadas(self, diags: List[Diagnostico]) -> set[str]:
        bloq: set[str] = set()
        for d in diags:
            if not (d.bloqueia_atuacao or d.severidade == Severidade.CRITICO):
                continue
            if d.codigo in COD_C1:
                bloq.add("C1")
            elif d.codigo in COD_C2:
                bloq.add("C2")
        return bloq

    def _viaveis(self, maq_bloq: set[str], prev: PredicaoOutput) -> List[str]:
        out = []
        for e in ESTADOS:
            c1, c2 = ESTADO_PARA_RELES[e]
            if ("C1" in maq_bloq and c1) or ("C2" in maq_bloq and c2):
                continue
            p = prev.previsoes_por_estado.get(e)
            if p is not None and not p.acionavel:
                continue
            out.append(e)
        return out

    # ============================ penalidades ============================ #
    def _pen_ciclagem(self, estado: str, atual: str) -> float:
        if estado == atual:
            return 0.0
        c1_a, c2_a = ESTADO_PARA_RELES[atual]
        c1_n, c2_n = ESTADO_PARA_RELES[estado]
        pen = 0.3
        if c2_a != c2_n:
            pen += 0.5  # alternar C2 (maior) custa mais
        if c1_a != c1_n:
            pen += 0.2
        return min(pen, 1.0)

    def _pen_manutencao(self, estado: str, diags: List[Diagnostico]) -> float:
        c1, c2 = ESTADO_PARA_RELES[estado]
        pen = 0.0
        for d in diags:
            if d.severidade not in (Severidade.ALTO, Severidade.CRITICO):
                continue
            if d.codigo in COD_C1 and c1:
                pen += 0.6
            elif d.codigo in COD_C2 and c2:
                pen += 0.6
        return min(pen, 1.0)

    def _pen_ocupacao(self, estado: str, taxa: float) -> float:
        cap = CAPACIDADE_RELATIVA[estado] / 3.0
        return round(max(0.0, taxa - cap), 3)

    def _custo(self, estado: str, x: OtimizacaoInput) -> float:
        w = self.cfg.pesos
        p = x.previsoes.previsoes_por_estado[estado]
        SP = x.SP if x.SP is not None else 24.0
        erro = abs(p.TRet_15min - SP) / 3.0
        energia = p.energia_30min_kWh / max(self.cfg.nominais.P_nominal_total_kW * 0.5, 1e-6)
        return (w.conforto * erro + w.energia * energia + w.overshoot * p.risco_overshoot
                + w.ciclagem * self._pen_ciclagem(estado, x.estado_atual.value)
                + w.manutencao * self._pen_manutencao(estado, x.diagnosticos)
                + w.saturacao * p.risco_saturacao
                + w.ocupacao * self._pen_ocupacao(estado, x.ocupacao.taxa_ocupacao))

    # ============================ helpers de capacidade ============================ #
    def _cap(self, estado: str) -> float:
        return CAPACIDADE_RELATIVA[estado]

    def _proximo_maior_viavel(self, atual: str, viaveis: List[str]) -> Optional[str]:
        cands = sorted([e for e in viaveis if self._cap(e) > self._cap(atual)],
                       key=self._cap)
        return cands[0] if cands else None

    def _proximo_menor_viavel(self, atual: str, viaveis: List[str]) -> Optional[str]:
        cands = sorted([e for e in viaveis if self._cap(e) < self._cap(atual)],
                       key=self._cap, reverse=True)
        return cands[0] if cands else None

    # ============================ execução ============================ #
    def run(self, entrada: OtimizacaoInput) -> OtimizacaoOutput:
        atual = entrada.estado_atual.value
        maq_bloq = self._maquinas_bloqueadas(entrada.diagnosticos)
        viaveis = self._viaveis(maq_bloq, entrada.previsoes)

        custos: Dict[str, float] = {
            e: (round(self._custo(e, entrada), 4) if e in viaveis else float("inf"))
            for e in ESTADOS
        }
        riscos: List[str] = []
        if maq_bloq:
            riscos.append(f"maquinas_bloqueadas: {sorted(maq_bloq)}")

        if not viaveis:
            return self._saida(EstadoOperacional.S0, Acao.BLOQUEAR_RECOMENDACAO, custos,
                               0.0, ["nenhum_estado_viavel"], riscos, 0.3,
                               int(ReasonCode.BLOQUEIO_DIAG_ELETRICO_CRITICO), entrada)

        prev = entrada.previsoes.previsoes_por_estado
        conf_atual = self.cfg.conforto
        SP = entrada.SP if entrada.SP is not None else 24.0
        p_atual = prev.get(atual)

        decisao = None  # (estado, acao, reason, motivo)

        # ---- (1) OVERSHOOT alto no estado atual ⇒ reduzir capacidade (regra 9) ----
        if p_atual and p_atual.risco_overshoot >= conf_atual.risco_alto:
            menor = self._proximo_menor_viavel(atual, viaveis)
            if menor is not None:
                decisao = (menor, Acao.REDUZIR_CAPACIDADE,
                           int(ReasonCode.REDUZIR_RISCO_OVERSHOOT),
                           f"overshoot_alto({p_atual.risco_overshoot:.2f})_reduzir")

        # ---- (2) SATURAÇÃO alta ⇒ aumentar capacidade (regra 10) ----
        if decisao is None and p_atual and p_atual.risco_saturacao >= conf_atual.risco_alto:
            maior = self._proximo_maior_viavel(atual, viaveis)
            if maior is not None and prev[maior].risco_saturacao < p_atual.risco_saturacao:
                # regra 5: só permitir S3 sob condição forte; senão limitar a S2.
                if maior == "S3" and not self._permite_s3(entrada):
                    maior = "S2" if "S2" in viaveis else maior
                reason = self._reason_aumento(maior, entrada)
                decisao = (maior, Acao.AUMENTAR_CAPACIDADE, reason,
                           f"saturacao_alta({p_atual.risco_saturacao:.2f})_aumentar")

        # ---- (3) Ajuste fino com C1 perto do SP (regra 3) ----
        if decisao is None and abs(entrada.features.Erro_SP) <= conf_atual.erro_ajuste_fino_C:
            if "S1" in viaveis and atual in ("S2", "S3"):
                decisao = ("S1", Acao.REDUZIR_CAPACIDADE,
                           int(ReasonCode.S1_AJUSTE_FINO), "ajuste_fino_C1_perto_do_SP")

        # ---- (4) Custo-mínimo com anti-ciclagem (regras 1, 2) ----
        if decisao is None:
            decisao = self._decisao_custo(atual, viaveis, custos, entrada)

        estado_rec, acao, reason, motivo = decisao
        # regra 5 (reforço): nunca recomendar S3 sem condição forte.
        if estado_rec == "S3" and not self._permite_s3(entrada) and "S2" in viaveis:
            estado_rec = "S2"
            acao = Acao.AUMENTAR_CAPACIDADE if self._cap("S2") > self._cap(atual) else Acao.TROCAR_ESTADO
            reason = self._reason_aumento("S2", entrada)
            motivo += "|S3_restrito_para_S2"

        ganho = 0.0
        if custos.get(atual, float("inf")) != float("inf") and estado_rec != atual:
            ganho = round(custos[atual] - custos[estado_rec], 4)

        confianca = round(min(entrada.previsoes.confianca_modelo, 0.85), 3)
        return self._saida(EstadoOperacional(estado_rec), acao, custos, ganho,
                           [motivo], riscos, confianca, reason, entrada)

    # ---- decisão por custo + anti-ciclagem ----
    def _decisao_custo(self, atual, viaveis, custos, entrada):
        viaveis_custo = {e: custos[e] for e in viaveis}
        melhor = min(viaveis_custo, key=viaveis_custo.get)
        c_atual = custos.get(atual, float("inf"))
        if c_atual == float("inf"):
            return (melhor, self._acao_por_capacidade(atual, melhor),
                    self._reason_aumento(melhor, entrada) if self._cap(melhor) > self._cap(atual)
                    else int(ReasonCode.REDUZIR_ECONOMIA), f"atual_inviavel->{melhor}")
        ganho_rel = (c_atual - viaveis_custo[melhor]) / max(abs(c_atual), 1e-6)
        if melhor == atual or ganho_rel < self.cfg.conforto.ganho_minimo_troca:
            reason = int(ReasonCode.MANTER_BAIXO_GANHO if melhor != atual
                         else ReasonCode.MANTER_ESTABILIDADE)
            return (atual, Acao.MANTER_ESTADO, reason, f"manter_{atual}_ganho({ganho_rel:.3f})")
        return (melhor, self._acao_por_capacidade(atual, melhor),
                self._reason_aumento(melhor, entrada) if self._cap(melhor) > self._cap(atual)
                else int(ReasonCode.REDUZIR_ECONOMIA),
                f"custo_{atual}->{melhor}_ganho({ganho_rel:.3f})")

    def _acao_por_capacidade(self, atual, novo) -> Acao:
        if self._cap(novo) > self._cap(atual):
            return Acao.AUMENTAR_CAPACIDADE
        if self._cap(novo) < self._cap(atual):
            return Acao.REDUZIR_CAPACIDADE
        return Acao.TROCAR_ESTADO

    # ---- regra 5: condições que liberam S3 ----
    def _permite_s3(self, x: OtimizacaoInput) -> bool:
        c = self.cfg.conforto
        erro_alto = abs(x.features.Erro_SP) >= c.erro_termico_alto_C
        alta_ocup = x.ocupacao.taxa_ocupacao >= 0.80
        pre_sessao = x.ocupacao.fase_sessao in (FaseSessao.ENTRADA_PUBLICO,
                                                FaseSessao.INICIO_SESSAO)
        carga_ext = (x.TExt is not None and x.TExt >= self.cfg.fdd.carga_ext_TExt_C)
        return erro_alto or alta_ocup or (pre_sessao and alta_ocup) or (carga_ext and erro_alto)

    # ---- reason code para aumento de capacidade ----
    def _reason_aumento(self, estado: str, x: OtimizacaoInput) -> int:
        if estado == "S3":
            if x.ocupacao.fase_sessao in (FaseSessao.ENTRADA_PUBLICO, FaseSessao.INICIO_SESSAO):
                return int(ReasonCode.S3_PRE_SESSAO_ALTA_OCUPACAO)
            if (x.TExt is not None and x.TExt >= self.cfg.fdd.carga_ext_TExt_C
                    and x.ocupacao.taxa_ocupacao >= 0.7):
                return int(ReasonCode.S3_ALTA_CARGA_EXT_INT)
            if abs(x.features.Erro_SP) >= self.cfg.conforto.erro_termico_alto_C:
                return int(ReasonCode.S3_ERRO_TERMICO_ALTO)
            return int(ReasonCode.S3_RECUPERACAO_TERMICA)
        if estado == "S2":
            if x.ocupacao.taxa_ocupacao >= 0.70:
                return int(ReasonCode.S2_ALTA_OCUPACAO)
            if x.UR is not None and x.UR >= self.cfg.fdd.carga_ext_UR_pct:
                return int(ReasonCode.S2_ALTA_UMIDADE)
            if x.estado_atual.value == "S1":
                return int(ReasonCode.S2_PREVISAO_SATURACAO_S1)
            return int(ReasonCode.S2_C1_INSUFICIENTE)
        if estado == "S1":
            return int(ReasonCode.S1_CARGA_LEVE)
        return int(ReasonCode.REDUZIR_ECONOMIA)

    # ---- bandas / offsets recomendados ----
    def _bandas(self, x: OtimizacaoInput) -> dict:
        b = self.cfg.bandas
        banda_C1 = b.banda_C1_default
        banda_C2 = b.banda_C2_default
        c2_off = b.c2_entry_offset_default
        sp_off = 0.0
        ativos = {d.codigo for d in x.diagnosticos}
        # Ciclagem diagnosticada ⇒ alargar bandas / atrasar entrada de C2.
        if "F13" in ativos:
            banda_C1 += 0.3
        if "F14" in ativos or "F16" in ativos:
            banda_C2 += 0.5
            c2_off += 0.5
        # Risco de overshoot ⇒ atrasar entrada de C2.
        p_atual = x.previsoes.previsoes_por_estado.get(x.estado_atual.value)
        if p_atual and p_atual.risco_overshoot >= self.cfg.conforto.risco_alto:
            c2_off += 0.5
        # Pré-sessão com alta ocupação prevista ⇒ pré-resfriamento (sp_offset negativo).
        if (x.ocupacao.fase_sessao in (FaseSessao.ENTRADA_PUBLICO, FaseSessao.INICIO_SESSAO)
                and x.ocupacao.taxa_ocupacao >= 0.6):
            sp_off = self.cfg.bandas.sp_offset_pre_sessao
        return {"banda_C1": round(banda_C1, 2), "banda_C2": round(banda_C2, 2),
                "c2_entry_offset": round(c2_off, 2), "sp_offset": round(sp_off, 2)}

    def _saida(self, estado, acao, custos, ganho, motivos, riscos, conf, reason, entrada):
        bandas = self._bandas(entrada)
        return OtimizacaoOutput(
            estado_recomendado=estado, acao=acao, custos=custos,
            ganho_estimado=ganho, motivos=motivos, riscos=riscos,
            confianca_otimizacao=conf, reason_code_sugerido=reason,
            **bandas)
