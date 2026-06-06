"""
Skill 01 — Aquisição e Contexto  (hvac-data-context-skill)

Responsabilidade ÚNICA: validar dados, limpar ruídos, calcular features primárias
e identificar o estado operacional atual (S0..S3). NÃO prevê, NÃO diagnostica,
NÃO otimiza, NÃO comanda o PLC.

Garantias:
- Se sensores principais (TRet, TIns, SP) forem inválidos -> dados_validos=False
  e o Orquestrador bloqueia a recomendação.
- Todas as features que dependem de grandezas ausentes/ inválidas ficam None ou 0,
  nunca inventadas.
- Faixas físicas são parametrizáveis via Config.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from common.config import Config, CONFIG_PADRAO, RELES_PARA_ESTADO
from common.schemas import (
    ContextoOutput,
    EstadoOperacional,
    Features,
    LeituraBruta,
    QualidadeDados,
)
from common.skill_base import Skill

# Sensores cuja invalidez derruba dados_validos (essenciais ao controle térmico).
SENSORES_PRINCIPAIS = ("TRet", "TIns", "SP")


def _media(valores: List[Optional[float]]) -> Optional[float]:
    validos = [v for v in valores if v is not None]
    if not validos:
        return None
    return sum(validos) / len(validos)


def _desbalanceamento(fases: List[Optional[float]], media: Optional[float]) -> Optional[float]:
    """max(|fase - media|) / media * 100. Retorna None se não computável."""
    if media is None or media == 0:
        return None
    validas = [f for f in fases if f is not None]
    if len(validas) < 2:
        return None
    desvio = max(abs(f - media) for f in validas)
    return desvio / media * 100.0


def _taxa_por_min(
    atual: Optional[float],
    anterior: Optional[float],
    intervalo_s: Optional[float],
) -> float:
    """Variação por minuto entre amostra atual e anterior. 0.0 se indisponível."""
    if atual is None or anterior is None or not intervalo_s or intervalo_s <= 0:
        return 0.0
    return (atual - anterior) / (intervalo_s / 60.0)


class DataContextSkill(Skill[LeituraBruta, ContextoOutput]):
    nome = "hvac-data-context-skill"
    versao = "1.0.0"

    def __init__(self, config: Config = CONFIG_PADRAO):
        self.cfg = config

    # ------------------------------------------------------------------ #
    # Validação de faixas físicas
    # ------------------------------------------------------------------ #
    def _fora_de_faixa(self, nome: str, valor: Optional[float],
                       faixa: Tuple[float, float]) -> bool:
        if valor is None:
            return True
        return not (faixa[0] <= valor <= faixa[1])

    def _validar_sensores(self, x: LeituraBruta) -> Tuple[List[str], List[str]]:
        """Retorna (sensores_invalidos, avisos_qualidade)."""
        f = self.cfg.faixas
        invalidos: List[str] = []
        avisos: List[str] = []

        checagens = {
            "TRet": (x.TRet, f.TRet),
            "TIns": (x.TIns, f.TIns),
            "TExt": (x.TExt, f.TExt),
            "UR": (x.UR, f.UR),
            "SP": (x.SP, f.SP),
        }
        for nome, (valor, faixa) in checagens.items():
            if self._fora_de_faixa(nome, valor, faixa):
                invalidos.append(nome)

        # Detecção simples de sensor travado: valor idêntico ao da amostra anterior
        # em variáveis térmicas que normalmente variam. Apenas AVISO (não invalida).
        ant = x.amostra_anterior
        if ant is not None:
            for nome in ("TRet", "TIns", "UR"):
                a = getattr(x, nome)
                b = getattr(ant, nome)
                if a is not None and b is not None and a == b:
                    avisos.append(f"{nome}_possivelmente_travado")

        # Coerência elétrica: máquina ligada deve ter potência/corrente coerentes.
        if x.C1_ON and (x.P_C1 is None and _media([x.I1_C1, x.I2_C1, x.I3_C1]) is None):
            avisos.append("eletrica_C1_indisponivel_com_C1_ON")
        if x.C2_ON and (x.P_C2 is None and _media([x.I1_C2, x.I2_C2, x.I3_C2]) is None):
            avisos.append("eletrica_C2_indisponivel_com_C2_ON")

        return invalidos, avisos

    # ------------------------------------------------------------------ #
    # Cálculo de features
    # ------------------------------------------------------------------ #
    def _calcular_features(self, x: LeituraBruta) -> Features:
        feat = Features()

        # --- Térmicas ---
        if x.TRet is not None and x.TIns is not None:
            feat.DeltaT = x.TRet - x.TIns
        if x.TRet is not None and x.SP is not None:
            feat.Erro_SP = x.TRet - x.SP
            feat.Erro_abs_SP = abs(feat.Erro_SP)
        if x.TExt is not None and x.TRet is not None:
            feat.Lift_Ext_Ret = x.TExt - x.TRet

        # --- Taxas (dependem de amostra anterior) ---
        ant = x.amostra_anterior
        dt = x.intervalo_anterior_s
        if ant is not None:
            feat.Taxa_TRet = _taxa_por_min(x.TRet, ant.TRet, dt)
            feat.Taxa_TIns = _taxa_por_min(x.TIns, ant.TIns, dt)
            feat.Taxa_UR = _taxa_por_min(x.UR, ant.UR, dt)

        # --- Elétricas (None tratado como 0 quando a máquina está desligada) ---
        p_c1 = x.P_C1 if x.P_C1 is not None else (0.0 if not x.C1_ON else None)
        p_c2 = x.P_C2 if x.P_C2 is not None else (0.0 if not x.C2_ON else None)
        q_c1 = x.Q_C1 if x.Q_C1 is not None else (0.0 if not x.C1_ON else None)
        q_c2 = x.Q_C2 if x.Q_C2 is not None else (0.0 if not x.C2_ON else None)
        s_c1 = x.S_C1 if x.S_C1 is not None else (0.0 if not x.C1_ON else None)
        s_c2 = x.S_C2 if x.S_C2 is not None else (0.0 if not x.C2_ON else None)

        feat.P_total_kW = (p_c1 or 0.0) + (p_c2 or 0.0)
        feat.Q_total = (q_c1 or 0.0) + (q_c2 or 0.0)
        feat.S_total = (s_c1 or 0.0) + (s_c2 or 0.0)

        if s_c1 and s_c1 > 0 and p_c1 is not None:
            feat.FP_C1 = p_c1 / s_c1
        if s_c2 and s_c2 > 0 and p_c2 is not None:
            feat.FP_C2 = p_c2 / s_c2
        if feat.S_total > 0:
            feat.FP_total = feat.P_total_kW / feat.S_total

        # Médias e desbalanceamentos por máquina
        feat.Vmed_C1 = _media([x.V1_C1, x.V2_C1, x.V3_C1])
        feat.Vmed_C2 = _media([x.V1_C2, x.V2_C2, x.V3_C2])
        feat.Imed_C1 = _media([x.I1_C1, x.I2_C1, x.I3_C1])
        feat.Imed_C2 = _media([x.I1_C2, x.I2_C2, x.I3_C2])
        feat.Desbal_V_C1 = _desbalanceamento([x.V1_C1, x.V2_C1, x.V3_C1], feat.Vmed_C1)
        feat.Desbal_V_C2 = _desbalanceamento([x.V1_C2, x.V2_C2, x.V3_C2], feat.Vmed_C2)
        feat.Desbal_I_C1 = _desbalanceamento([x.I1_C1, x.I2_C1, x.I3_C1], feat.Imed_C1)
        feat.Desbal_I_C2 = _desbalanceamento([x.I1_C2, x.I2_C2, x.I3_C2], feat.Imed_C2)

        # Índice de eficiência relativo (NÃO é COP). Só faz sentido com consumo > 0.
        if feat.P_total_kW > 0:
            feat.Indice_Efic = 100.0 * feat.DeltaT / feat.P_total_kW

        return feat

    # ------------------------------------------------------------------ #
    # Estado operacional
    # ------------------------------------------------------------------ #
    def _identificar_estado(self, x: LeituraBruta) -> EstadoOperacional:
        estado = RELES_PARA_ESTADO.get((bool(x.C1_ON), bool(x.C2_ON)), "S0")
        return EstadoOperacional(estado)

    # ------------------------------------------------------------------ #
    # Qualidade dos dados
    # ------------------------------------------------------------------ #
    def _qualidade(self, invalidos: List[str], avisos: List[str]) -> QualidadeDados:
        principais_invalidos = [s for s in invalidos if s in SENSORES_PRINCIPAIS]
        if principais_invalidos:
            return QualidadeDados.RUIM
        if invalidos or len(avisos) >= 2:
            return QualidadeDados.MEDIA
        if avisos:
            return QualidadeDados.MEDIA
        return QualidadeDados.BOA

    # ------------------------------------------------------------------ #
    # Execução
    # ------------------------------------------------------------------ #
    def run(self, entrada: LeituraBruta) -> ContextoOutput:
        invalidos, avisos = self._validar_sensores(entrada)
        estado = self._identificar_estado(entrada)
        features = self._calcular_features(entrada)
        qualidade = self._qualidade(invalidos, avisos)

        bloqueios: List[str] = []
        principais_invalidos = [s for s in invalidos if s in SENSORES_PRINCIPAIS]
        if principais_invalidos:
            bloqueios.append(
                "sensores_principais_invalidos: " + ",".join(principais_invalidos)
            )
        if entrada.ALARME_CRITICO:
            bloqueios.append("alarme_critico_ativo")
        if not entrada.AUTO:
            bloqueios.append("auto_desligado")
        if not entrada.PERMISSAO_GERAL:
            bloqueios.append("permissao_geral_negada")

        dados_validos = len(principais_invalidos) == 0

        return ContextoOutput(
            sala_id=entrada.sala_id,
            timestamp=entrada.timestamp,
            dados_validos=dados_validos,
            sensores_invalidos=invalidos,
            qualidade_dados=qualidade,
            estado_atual=estado,
            features=features,
            bloqueios=bloqueios,
        )
