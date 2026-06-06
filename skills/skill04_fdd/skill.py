"""
Skill 04 — FDD / Diagnóstico / Manutenção  (hvac-fdd-maintenance-skill)

IMPLEMENTAÇÃO COMPLETA da matriz FDD (F01–F20) + camada de inferência combinada.

Regras instantâneas: F01, F02, F05–F12, F15, F17, F18.
Regras com janela temporal: F03 (queda de TRet em 15 min), F04 (amplitude de DeltaT
em 10 min), F13/F14 (partidas/h), F16 (transições/h).
Regras com baseline histórico: F19 (Indice_Efic do dia vs. baseline), F20 (tempo
para SP vs. baseline).

Inferência combinada (diagnósticos fortes): F01+F02+F20, F03, F05+F06, F07+F08,
F14+F15, F17 isolado, F18, F19+F20.

SEGURANÇA: diagnósticos elétricos críticos marcam `bloqueia_atuacao=True` e a
máquina (C1/C2) afetada, impedindo Skill 05 / Orquestrador de energizá-la.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from common.config import Config, CONFIG_PADRAO
from common.history import Baselines, JanelaHistorica
from common.schemas import (
    Diagnostico,
    EstadoOperacional,
    FaseSessao,
    FDDOutput,
    Features,
    NivelRisco,
    OcupacaoOutput,
    Severidade,
)
from common.skill_base import Skill

_PESO_SEVERIDADE = {
    Severidade.INFORMATIVO: 0,
    Severidade.BAIXO: 5,
    Severidade.MEDIO: 12,
    Severidade.ALTO: 25,
    Severidade.CRITICO: 45,
}
COD_C1 = {"F05", "F06", "F09", "F11"}
COD_C2 = {"F07", "F08", "F10", "F12"}


class FDDInput(BaseModel):
    sala_id: str
    timestamp: str
    estado_atual: EstadoOperacional
    features: Features
    ocupacao: OcupacaoOutput
    C1_ON: bool = False
    C2_ON: bool = False
    TExt: Optional[float] = None
    UR: Optional[float] = None
    TRet: Optional[float] = None
    SP: Optional[float] = None
    tempo_C1_ligada_s: float = 0.0
    tempo_C2_ligada_s: float = 0.0
    partidas_C1_h: int = 0
    partidas_C2_h: int = 0
    transicoes_estado_h: int = 0
    # Contexto temporal
    historico: JanelaHistorica = Field(default_factory=JanelaHistorica)
    baselines: Optional[Baselines] = None
    indice_efic_dia: Optional[float] = None
    tempo_para_SP_atual_min: Optional[float] = None


class FDDSkill(Skill[FDDInput, FDDOutput]):
    nome = "hvac-fdd-maintenance-skill"
    versao = "1.0.0"

    def __init__(self, config: Config = CONFIG_PADRAO):
        self.cfg = config

    # ================================================================= #
    def run(self, entrada: FDDInput) -> FDDOutput:
        diags: List[Diagnostico] = []
        diags += self._termicas_instantaneas(entrada)
        diags += self._eletrico("C1", entrada.C1_ON, entrada.features.Desbal_V_C1,
                                entrada.features.Desbal_I_C1, entrada.features.Imed_C1,
                                entrada.features.FP_C1, self.cfg.nominais.I_nom_C1,
                                self.cfg.nominais.FP_min_C1)
        diags += self._eletrico("C2", entrada.C2_ON, entrada.features.Desbal_V_C2,
                                entrada.features.Desbal_I_C2, entrada.features.Imed_C2,
                                entrada.features.FP_C2, self.cfg.nominais.I_nom_C2,
                                self.cfg.nominais.FP_min_C2)
        diags += self._ambiental_ocupacao(entrada)
        diags += self._janelas_temporais(entrada)
        diags += self._ciclagem(entrada)
        diags += self._baseline(entrada)

        return self._consolidar(diags, entrada)

    # ----------------------------------------------------------------- #
    # Térmicas instantâneas: F01, F02, F15
    # ----------------------------------------------------------------- #
    def _termicas_instantaneas(self, x: FDDInput) -> List[Diagnostico]:
        f, fdd, nom = x.features, self.cfg.fdd, self.cfg.nominais
        out: List[Diagnostico] = []
        ligado = x.C1_ON or x.C2_ON
        tempo_max_lig = max(x.tempo_C1_ligada_s, x.tempo_C2_ligada_s)

        if (ligado and tempo_max_lig > fdd.tempo_min_ligado_diag_s
                and f.DeltaT < fdd.deltaT_baixo_C
                and f.Erro_abs_SP > fdd.erro_sp_significativo_C):
            out.append(Diagnostico(
                codigo="F01", descricao="Baixa capacidade termica",
                severidade=Severidade.ALTO, confianca=0.7,
                evidencias=[f"DeltaT={f.DeltaT:.1f}<{fdd.deltaT_baixo_C}",
                            f"Erro_SP={f.Erro_SP:.1f}", f"t_lig={tempo_max_lig:.0f}s"],
                diagnostico_provavel="serpentina suja / falta de gas / filtro sujo / carga alta",
                acao_recomendada="inspecionar troca termica, carga de gas e filtros",
            ))
        if (f.P_total_kW > fdd.p_total_alto_frac * nom.P_nominal_total_kW
                and f.DeltaT < fdd.deltaT_baixo_consumo_C
                and f.Erro_abs_SP > fdd.erro_sp_significativo_C):
            out.append(Diagnostico(
                codigo="F02", descricao="Consumo alto sem resposta termica",
                severidade=Severidade.ALTO, confianca=0.65,
                evidencias=[f"P_total={f.P_total_kW:.1f}kW", f"DeltaT={f.DeltaT:.1f}"],
                diagnostico_provavel="alto consumo com baixa remocao de calor",
                acao_recomendada="verificar carga de gas, compressor e troca termica",
            ))
        if f.Erro_SP < -self.cfg.conforto.limite_overshoot_C:
            out.append(Diagnostico(
                codigo="F15", descricao="Overshoot termico",
                severidade=Severidade.MEDIO, confianca=0.6,
                evidencias=[f"Erro_SP={f.Erro_SP:.1f} < -{self.cfg.conforto.limite_overshoot_C}"],
                diagnostico_provavel="capacidade excessiva proximo ao setpoint",
                acao_recomendada="reduzir capacidade / ajustar banda / atrasar entrada de C2",
            ))
        return out

    # ----------------------------------------------------------------- #
    # Elétricas: F05/F06/F09/F11 (C1) e F07/F08/F10/F12 (C2)
    # ----------------------------------------------------------------- #
    def _eletrico(self, maq: str, on: bool, desbal_v: Optional[float],
                  desbal_i: Optional[float], imed: Optional[float],
                  fp: Optional[float], i_nom: float, fp_min: float) -> List[Diagnostico]:
        if not on:
            return []
        fdd = self.cfg.fdd
        cod = {"C1": ("F05", "F06", "F09", "F11"), "C2": ("F07", "F08", "F10", "F12")}[maq]
        out: List[Diagnostico] = []

        if desbal_v is not None and desbal_v > fdd.desbal_V_pct:
            out.append(Diagnostico(
                codigo=cod[0], descricao=f"Desbalanceamento de tensao {maq}",
                severidade=Severidade.ALTO, confianca=0.7,
                evidencias=[f"Desbal_V_{maq}={desbal_v:.1f}% > {fdd.desbal_V_pct}%"],
                diagnostico_provavel=f"problema eletrico {maq} (tensao/alimentacao)",
                acao_recomendada="verificar alimentacao/fases/conexoes",
                bloqueia_atuacao=True))
        if desbal_i is not None and desbal_i > fdd.desbal_I_pct:
            out.append(Diagnostico(
                codigo=cod[1], descricao=f"Desbalanceamento de corrente {maq}",
                severidade=Severidade.ALTO, confianca=0.7,
                evidencias=[f"Desbal_I_{maq}={desbal_i:.1f}% > {fdd.desbal_I_pct}%"],
                diagnostico_provavel=f"problema eletrico {maq} (enrolamento/contatos)",
                acao_recomendada="verificar enrolamentos/contatores",
                bloqueia_atuacao=True))
        if imed is not None and imed > fdd.corrente_alta_frac * i_nom:
            out.append(Diagnostico(
                codigo=cod[2], descricao=f"Corrente alta {maq}",
                severidade=Severidade.CRITICO, confianca=0.75,
                evidencias=[f"Imed_{maq}={imed:.1f}A > {fdd.corrente_alta_frac*i_nom:.1f}A"],
                diagnostico_provavel=f"sobrecorrente {maq}",
                acao_recomendada="reduzir/parar maquina; inspecao urgente",
                bloqueia_atuacao=True))
        if fp is not None and fp < fp_min:
            out.append(Diagnostico(
                codigo=cod[3], descricao=f"Fator de potencia anormal {maq}",
                severidade=Severidade.MEDIO, confianca=0.6,
                evidencias=[f"FP_{maq}={fp:.2f} < {fp_min}"],
                diagnostico_provavel=f"FP baixo {maq}",
                acao_recomendada="verificar carga/compressor/capacitores"))
        return out

    # ----------------------------------------------------------------- #
    # Ambiental / ocupação: F17, F18
    # ----------------------------------------------------------------- #
    def _ambiental_ocupacao(self, x: FDDInput) -> List[Diagnostico]:
        f, fdd = x.features, self.cfg.fdd
        out: List[Diagnostico] = []
        if (x.TExt is not None and x.UR is not None
                and x.TExt > fdd.carga_ext_TExt_C and x.UR > fdd.carga_ext_UR_pct
                and f.Erro_abs_SP > 1.5 and f.P_total_kW > 0):
            out.append(Diagnostico(
                codigo="F17", descricao="Alta carga ambiental",
                severidade=Severidade.INFORMATIVO, confianca=0.6,
                evidencias=[f"TExt={x.TExt}", f"UR={x.UR}", f"Erro_SP={f.Erro_SP:.1f}"],
                diagnostico_provavel="alta carga ambiental (nao necessariamente falha)",
                acao_recomendada="contextualizar consumo; nao classificar como falha isolada"))
        if (x.ocupacao.taxa_ocupacao > fdd.ocupacao_alta_frac
                and f.Taxa_UR > 0 and f.Taxa_TRet > 0 and f.P_total_kW > 0):
            out.append(Diagnostico(
                codigo="F18", descricao="Carga termica alta por ocupacao",
                severidade=Severidade.INFORMATIVO, confianca=0.6,
                evidencias=[f"taxa_ocupacao={x.ocupacao.taxa_ocupacao:.2f}",
                            f"Taxa_UR={f.Taxa_UR:.2f}", f"Taxa_TRet={f.Taxa_TRet:.2f}"],
                diagnostico_provavel="carga interna elevada por publico",
                acao_recomendada="antecipar capacidade; nao classificar como falha"))
        return out

    # ----------------------------------------------------------------- #
    # Janelas temporais: F03 (baixa vazão), F04 (DeltaT instável)
    # ----------------------------------------------------------------- #
    def _janelas_temporais(self, x: FDDInput) -> List[Diagnostico]:
        f, fdd = x.features, self.cfg.fdd
        out: List[Diagnostico] = []
        hist = x.historico

        # F03: DeltaT alto + erro alto + TRet não cai >=0.5 °C em 15 min.
        if (f.DeltaT > fdd.deltaT_alto_C and f.Erro_abs_SP > fdd.erro_sp_significativo_C):
            trets_15 = hist.valores("TRet", 15.0, x.timestamp)
            if trets_15 and x.TRet is not None:
                queda = max(trets_15) - x.TRet  # quanto caiu do pico recente até agora
                if queda < fdd.queda_TRet_min_C_15min:
                    out.append(Diagnostico(
                        codigo="F03", descricao="Suspeita de baixa vazao de ar",
                        severidade=Severidade.ALTO, confianca=0.65,
                        evidencias=[f"DeltaT={f.DeltaT:.1f}>{fdd.deltaT_alto_C}",
                                    f"queda_TRet_15min={queda:.2f}<{fdd.queda_TRet_min_C_15min}"],
                        diagnostico_provavel="filtro sujo / ventilador fraco / duto obstruido",
                        acao_recomendada="verificar filtros, ventilador e dutos"))

        # F04: amplitude de DeltaT em 10 min > limite.
        deltas_10 = hist.valores("DeltaT", 10.0, x.timestamp)
        if len(deltas_10) >= 2:
            amplitude = max(deltas_10) - min(deltas_10)
            if amplitude > fdd.deltaT_instavel_C:
                out.append(Diagnostico(
                    codigo="F04", descricao="DeltaT instavel",
                    severidade=Severidade.MEDIO, confianca=0.6,
                    evidencias=[f"amplitude_DeltaT_10min={amplitude:.1f}>{fdd.deltaT_instavel_C}"],
                    diagnostico_provavel="sensor instavel / vazao irregular / controle oscilando",
                    acao_recomendada="verificar sensores e estabilidade do controle"))
        return out

    # ----------------------------------------------------------------- #
    # Ciclagem: F13 (C1), F14 (C2), F16 (transições)
    # ----------------------------------------------------------------- #
    def _ciclagem(self, x: FDDInput) -> List[Diagnostico]:
        cic = self.cfg.ciclagem
        out: List[Diagnostico] = []
        if x.partidas_C1_h > cic.partidas_C1_h_max:
            out.append(Diagnostico(
                codigo="F13", descricao="Ciclagem excessiva C1",
                severidade=Severidade.MEDIO, confianca=0.7,
                evidencias=[f"partidas_C1_h={x.partidas_C1_h}>{cic.partidas_C1_h_max}"],
                diagnostico_provavel="ciclagem alta C1 (banda estreita / carga oscilante)",
                acao_recomendada="alargar banda / revisar histerese C1"))
        if x.partidas_C2_h > cic.partidas_C2_h_max:
            out.append(Diagnostico(
                codigo="F14", descricao="Ciclagem excessiva C2",
                severidade=Severidade.ALTO, confianca=0.7,
                evidencias=[f"partidas_C2_h={x.partidas_C2_h}>{cic.partidas_C2_h_max}"],
                diagnostico_provavel="ciclagem alta C2 (mais critica: capacidade ~2x C1)",
                acao_recomendada="aumentar tempos minimos/offset de entrada de C2"))
        if x.transicoes_estado_h > cic.transicoes_estado_h_max:
            out.append(Diagnostico(
                codigo="F16", descricao="Troca excessiva de estado",
                severidade=Severidade.MEDIO, confianca=0.65,
                evidencias=[f"transicoes_h={x.transicoes_estado_h}>{cic.transicoes_estado_h_max}"],
                diagnostico_provavel="instabilidade de decisao / banda/custo mal calibrados",
                acao_recomendada="aumentar ganho minimo de troca / penalidade de ciclagem"))
        return out

    # ----------------------------------------------------------------- #
    # Baseline: F19 (eficiência degradada), F20 (tempo de resposta degradado)
    # ----------------------------------------------------------------- #
    def _baseline(self, x: FDDInput) -> List[Diagnostico]:
        if x.baselines is None:
            return []
        fdd = self.cfg.fdd
        out: List[Diagnostico] = []
        base = x.baselines.buscar(
            x.estado_atual.value, x.TExt, x.UR,
            x.ocupacao.taxa_ocupacao, x.ocupacao.fase_sessao)
        if base is None:
            return []

        if (x.indice_efic_dia is not None and base.indice_efic_medio
                and base.indice_efic_medio > 0):
            frac = x.indice_efic_dia / base.indice_efic_medio
            if frac < fdd.efic_degradada_frac:
                out.append(Diagnostico(
                    codigo="F19", descricao="Degradacao historica de eficiencia",
                    severidade=Severidade.ALTO, confianca=0.6,
                    evidencias=[f"Indice_Efic_dia={x.indice_efic_dia:.1f} "
                                f"({frac*100:.0f}% do baseline {base.indice_efic_medio:.1f})"],
                    diagnostico_provavel="degradacao progressiva de desempenho",
                    acao_recomendada="programar manutencao preventiva"))

        if (x.tempo_para_SP_atual_min is not None and base.tempo_para_SP_medio_min
                and base.tempo_para_SP_medio_min > 0):
            frac = x.tempo_para_SP_atual_min / base.tempo_para_SP_medio_min
            if frac > fdd.tempo_resposta_degradado_frac:
                out.append(Diagnostico(
                    codigo="F20", descricao="Tempo de resposta degradado",
                    severidade=Severidade.MEDIO, confianca=0.6,
                    evidencias=[f"tempo_para_SP={x.tempo_para_SP_atual_min:.0f}min "
                                f"({frac*100:.0f}% do baseline {base.tempo_para_SP_medio_min:.0f}min)"],
                    diagnostico_provavel="resposta termica mais lenta que o esperado",
                    acao_recomendada="inspecionar troca termica/vazao; correlacionar com F01/F03"))
        return out

    # ----------------------------------------------------------------- #
    # Inferência combinada + consolidação
    # ----------------------------------------------------------------- #
    def _consolidar(self, diags: List[Diagnostico], x: FDDInput) -> FDDOutput:
        ativos = {d.codigo for d in diags}
        inferencias = self._inferir(ativos)

        penalidade = sum(_PESO_SEVERIDADE[d.severidade] for d in diags)
        health = max(0, 100 - penalidade)

        if any(d.severidade == Severidade.CRITICO for d in diags):
            risco = NivelRisco.CRITICO
        elif any(d.severidade == Severidade.ALTO for d in diags):
            risco = NivelRisco.ALTO
        elif any(d.severidade == Severidade.MEDIO for d in diags):
            risco = NivelRisco.MEDIO
        else:
            risco = NivelRisco.BAIXO

        # Diagnóstico principal: inferência forte tem prioridade; senão maior severidade.
        if inferencias:
            principal = inferencias[0]
        elif diags:
            d = max(diags, key=lambda y: (_PESO_SEVERIDADE[y.severidade], y.confianca))
            principal = f"{d.codigo}: {d.descricao}"
        else:
            principal = ""

        return FDDOutput(
            diagnosticos=diags, inferencias=inferencias,
            health_score=health, diagnostico_principal=principal,
            risco_manutencao=risco)

    def _inferir(self, a: set[str]) -> List[str]:
        inf: List[str] = []
        if {"F07", "F08"} <= a:
            inf.append("DIAGNOSTICO FORTE: problema eletrico em C2 (F07+F08)")
        if {"F05", "F06"} <= a:
            inf.append("DIAGNOSTICO FORTE: problema eletrico em C1 (F05+F06)")
        if {"F01", "F02", "F20"} <= a:
            inf.append("DIAGNOSTICO FORTE: degradacao termica / baixa capacidade (F01+F02+F20)")
        if {"F19", "F20"} <= a:
            inf.append("DIAGNOSTICO FORTE: degradacao progressiva (F19+F20)")
        if "F03" in a:
            inf.append("DIAGNOSTICO FORTE: baixa vazao de ar (F03)")
        if {"F14", "F15"} <= a:
            inf.append("ATENCAO: C2 entrando agressivamente / capacidade excessiva perto do SP (F14+F15)")
        if "F18" in a:
            inf.append("CONTEXTO: carga interna alta por ocupacao (F18)")
        # F17 isolado (sem nenhuma falha real) => apenas contexto ambiental.
        falhas_reais = a - {"F17", "F18"}
        if "F17" in a and not falhas_reais:
            inf.append("CONTEXTO: alta carga ambiental isolada — NAO classificar como falha (F17)")
        return inf
