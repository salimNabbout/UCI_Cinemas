"""
Skill 03 — Predição Térmica-Energética  (hvac-thermal-energy-prediction-skill)

IMPLEMENTAÇÃO: modelo térmico de 1ª ordem (RC) CALIBRÁVEL + simulação de cenários
futuros para CADA estado candidato (S0..S3) nos horizontes 5/10/15/30/60 min.

Não prevê apenas o estado atual: simula todos os estados para alimentar a função
custo da Skill 05. Respeita Capacidade(S3) ≥ S2 ≥ S1 ≥ S0.

Ponto de extensão para ML: passe um objeto com `prever_serie(estado, contexto,
horizontes) -> dict[min->TRet]` no parâmetro `preditor_ml`. Quando ausente, usa o
modelo físico. A migração para LightGBM/XGBoost/ARX (com validação walk-forward) é a
evolução natural — o contrato de saída permanece o mesmo.

Modelo físico (passo de 1 min):
    TRet_{t+1} = TRet_t + k_ext*(TExt - TRet_t) + q_pessoas*n_norm
                 + q_ur*ur_norm - cooling_por_capacidade*Capacidade(estado)
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Protocol

from pydantic import BaseModel, Field

from common.config import (
    CAPACIDADE_RELATIVA,
    Config,
    CONFIG_PADRAO,
    ESTADO_PARA_RELES,
)
from common.schemas import (
    EstadoOperacional,
    Features,
    OcupacaoOutput,
    PredicaoOutput,
    PrevisaoEstado,
)
from common.skill_base import Skill

HORIZONTES = [5, 10, 15, 30, 60]
ESTADOS = ["S0", "S1", "S2", "S3"]


class PreditorML(Protocol):
    """Interface opcional para um modelo de ML treinado."""
    def prever_serie(self, estado: str, contexto: "PredicaoInput",
                     horizontes: List[int]) -> Dict[int, float]: ...


class PredicaoInput(BaseModel):
    sala_id: str
    timestamp: str
    estado_atual: EstadoOperacional
    features: Features
    ocupacao: OcupacaoOutput
    TExt: Optional[float] = None
    TRet: Optional[float] = None
    SP: Optional[float] = None
    UR: Optional[float] = None
    estados_bloqueados: List[str] = Field(default_factory=list)
    historico_recente: list = Field(default_factory=list)
    baselines: dict = Field(default_factory=dict)


def _sigmoide(x: float, k: float) -> float:
    return 1.0 / (1.0 + math.exp(-k * x))


class PredictionSkill(Skill[PredicaoInput, PredicaoOutput]):
    nome = "hvac-thermal-energy-prediction-skill"
    versao = "1.0.0"

    def __init__(self, config: Config = CONFIG_PADRAO, preditor_ml: Optional[PreditorML] = None):
        self.cfg = config
        self.ml = preditor_ml

    # ----------------------------------------------------------------- #
    def _serie_completa(self, estado: str, x: PredicaoInput) -> List[float]:
        """Retorna TRet para minutos 1..60 (modelo físico, p/ riscos e tempo_SP)."""
        p = self.cfg.termico
        SP = x.SP if x.SP is not None else 24.0
        T0 = x.TRet if x.TRet is not None else (SP + (x.features.Erro_SP or 0.0))
        TExt = x.TExt if x.TExt is not None else T0
        UR = x.UR if x.UR is not None else 50.0
        cap = CAPACIDADE_RELATIVA[estado]
        n_norm = max(0.0, min(x.ocupacao.taxa_ocupacao, 1.0))
        ur_norm = (UR - 50.0) / 50.0
        serie = []
        T = T0
        for _ in range(60):
            dT = (p.k_ext * (TExt - T) + p.q_pessoas * n_norm
                  + p.q_ur * ur_norm - p.cooling_por_capacidade * cap)
            T += dT
            serie.append(T)
        return serie

    def _potencia_estado(self, estado: str) -> float:
        c1_on, c2_on = ESTADO_PARA_RELES[estado]
        return ((self.cfg.nominais.P_nom_C1_kW if c1_on else 0.0)
                + (self.cfg.nominais.P_nom_C2_kW if c2_on else 0.0))

    def _simular_estado(self, estado: str, x: PredicaoInput) -> PrevisaoEstado:
        SP = x.SP if x.SP is not None else 24.0
        serie_full = self._serie_completa(estado, x)  # índices 0..59 = min 1..60

        # ML opcional sobrescreve os pontos de horizonte se disponível.
        pontos = {h: serie_full[h - 1] for h in HORIZONTES}
        if self.ml is not None:
            try:
                ml_pts = self.ml.prever_serie(estado, x, HORIZONTES)
                pontos.update({h: ml_pts[h] for h in HORIZONTES if h in ml_pts})
            except Exception:
                pass  # fallback silencioso ao modelo físico

        p = self.cfg.termico
        # Riscos calibrados por sigmoide.
        min_T = min(serie_full)
        limite_over = SP - self.cfg.conforto.limite_overshoot_C
        risco_overshoot = _sigmoide(limite_over - min_T, p.k_sigmoide_risco)
        limite_sat = SP + self.cfg.conforto.limite_saturacao_C
        T15 = pontos[15]
        risco_saturacao = _sigmoide(T15 - limite_sat, p.k_sigmoide_risco)

        # Tempo para atingir SP (primeiro minuto em que TRet <= SP).
        tempo_sp = next((i + 1 for i, t in enumerate(serie_full) if t <= SP), 60.0)

        p_estado = self._potencia_estado(estado)
        energia_30 = p_estado * 0.5  # kWh em 30 min

        return PrevisaoEstado(
            TRet_5min=round(pontos[5], 3), TRet_10min=round(pontos[10], 3),
            TRet_15min=round(pontos[15], 3), TRet_30min=round(pontos[30], 3),
            TRet_60min=round(pontos[60], 3),
            P_total_15min_kW=round(p_estado, 3),
            energia_30min_kWh=round(energia_30, 3),
            DeltaT_15min=round(max(0.0, x.features.DeltaT or 0.0), 3),
            tempo_para_SP_min=float(tempo_sp),
            risco_overshoot=round(risco_overshoot, 3),
            risco_saturacao=round(risco_saturacao, 3),
            acionavel=(estado not in x.estados_bloqueados),
        )

    # ----------------------------------------------------------------- #
    def run(self, entrada: PredicaoInput) -> PredicaoOutput:
        previsoes = {e: self._simular_estado(e, entrada) for e in ESTADOS}

        alertas: List[str] = []
        limites: List[str] = []
        if entrada.TExt is None or entrada.TRet is None:
            alertas.append("grandezas_ausentes_usando_fallback")
        if self.ml is None:
            limites.append("modelo_fisico_RC_nao_calibrado_substituir_por_ML")

        # Confiança: base do modelo, reduzida por dados ausentes.
        confianca = self.cfg.termico.confianca_base
        if entrada.TExt is None or entrada.TRet is None:
            confianca -= 0.15
        if self.ml is not None:
            confianca = max(confianca, 0.75)
        confianca = round(max(0.0, min(confianca, 0.95)), 3)

        return PredicaoOutput(
            previsoes_por_estado=previsoes,
            confianca_modelo=confianca,
            limites_modelo=limites,
            alertas_predicao=alertas,
        )
