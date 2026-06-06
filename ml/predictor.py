"""
Adaptador de predição por ML para a Skill 03.

Implementa o protocolo `PreditorML.prever_serie(estado, contexto, horizontes)`,
carregando o bundle treinado (joblib) e montando features na MESMA ordem do treino
(via `ml.dataset.construir_features`) — eliminando train/serve skew.

Uso:
    from ml.predictor import MLPreditor
    pred = MLPreditor.carregar("models/predictor.joblib")
    skill03 = PredictionSkill(preditor_ml=pred)

Counterfactual: para cada estado candidato, `cap` e `P_total` são ajustados ao
estado avaliado; as demais features vêm do contexto atual. Ver ressalva em ml/README.md.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Dict, List

import joblib

from common.config import CAPACIDADE_RELATIVA, CONFIG_PADRAO, ESTADO_PARA_RELES
from ml.dataset import FASE_COD, construir_features, construir_features_cf


def _potencia_estado(estado: str) -> float:
    c1, c2 = ESTADO_PARA_RELES[estado]
    return ((CONFIG_PADRAO.nominais.P_nom_C1_kW if c1 else 0.0)
            + (CONFIG_PADRAO.nominais.P_nom_C2_kW if c2 else 0.0))


def _hora_sin_cos(ts: str):
    try:
        dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
        minuto = dt.hour * 60 + dt.minute
        dow = dt.weekday()
    except (ValueError, TypeError):
        minuto, dow = 0, 0
    ang = 2 * math.pi * (minuto / 1440.0)
    return math.sin(ang), math.cos(ang), float(dow)


class MLPreditor:
    def __init__(self, bundle: dict):
        self.modelos = bundle["modelos_TRet"]
        self.modelo_potencia = bundle.get("modelo_potencia")
        self.horizontes = bundle["horizontes"]
        self.metricas = bundle.get("metricas", {})
        self.info = bundle.get("info", {})

    @classmethod
    def carregar(cls, caminho: str) -> "MLPreditor":
        return cls(joblib.load(caminho))

    def _features_estado(self, estado: str, contexto) -> List[float]:
        f = contexto.features
        TRet = contexto.TRet if contexto.TRet is not None else (
            (contexto.SP or 24.0) + (f.Erro_SP or 0.0))
        SP = contexto.SP if contexto.SP is not None else 24.0
        TExt = contexto.TExt if contexto.TExt is not None else TRet
        UR = contexto.UR if contexto.UR is not None else 50.0
        DeltaT = f.DeltaT or 0.0
        hora_sin, hora_cos, dow = _hora_sin_cos(contexto.timestamp)
        d = {
            "TRet": TRet, "TIns": TRet - DeltaT, "TExt": TExt, "UR": UR, "SP": SP,
            "DeltaT": DeltaT, "Erro_SP": f.Erro_SP or (TRet - SP),
            "Taxa_TRet": f.Taxa_TRet or 0.0,
            "P_total": _potencia_estado(estado),     # counterfactual: potência do estado
            "cap": CAPACIDADE_RELATIVA[estado],       # counterfactual: capacidade do estado
            "n_norm": min(contexto.ocupacao.taxa_ocupacao, 1.0),
            "fase_cod": FASE_COD.get(contexto.ocupacao.fase_sessao.value, 0),
            "hora_sin": hora_sin, "hora_cos": hora_cos, "dow_num": dow,
        }
        return construir_features(d)

    def prever_serie(self, estado: str, contexto, horizontes: List[int]) -> Dict[int, float]:
        X = [self._features_estado(estado, contexto)]
        out: Dict[int, float] = {}
        for h in horizontes:
            modelo = self.modelos.get(h)
            if modelo is not None:
                out[h] = float(modelo.predict(X)[0])
        return out

    def prever_potencia_15(self, estado: str, contexto) -> float:
        if self.modelo_potencia is None:
            return _potencia_estado(estado)
        return float(self.modelo_potencia.predict([self._features_estado(estado, contexto)])[0])


def _rc_integrar(estado: str, contexto, h: int) -> float:
    """Fallback físico RC: integra h passos mantendo o estado `estado`."""
    p = CONFIG_PADRAO.termico
    f = contexto.features
    SP = contexto.SP if contexto.SP is not None else 24.0
    T = contexto.TRet if contexto.TRet is not None else (SP + (f.Erro_SP or 0.0))
    TExt = contexto.TExt if contexto.TExt is not None else T
    UR = contexto.UR if contexto.UR is not None else 50.0
    cap = CAPACIDADE_RELATIVA[estado]
    n_norm = min(contexto.ocupacao.taxa_ocupacao, 1.0)
    ur_norm = (UR - 50.0) / 50.0
    for _ in range(h):
        T = (T + p.k_ext * (TExt - T) + p.q_pessoas * n_norm
             + p.q_ur * ur_norm - p.cooling_por_capacidade * cap)
    return T


class CFPreditor:
    """
    Preditor CONTRAFACTUAL por estado (resolve a limitação do modelo global).

    Cada (estado, horizonte) tem um modelo próprio treinado em janelas de estado
    constante, com features EXÓGENAS. Onde não há cobertura, usa fallback físico RC.
    Implementa o protocolo PreditorML, plugável na Skill 03.
    """

    def __init__(self, bundle: dict):
        self.modelos = bundle["modelos"]          # {estado: {h: modelo}}
        self.horizontes = bundle["horizontes"]
        self.cobertura = bundle.get("cobertura", {})
        self.suporte = bundle.get("suporte", {})  # {estado: {feat: [lo, hi]}}
        self.guard_feats = bundle.get("guard_feats", [])
        self.metricas = bundle.get("metricas", {})
        self.info = bundle.get("info", {})

    @classmethod
    def carregar(cls, caminho: str) -> "CFPreditor":
        return cls(joblib.load(caminho))

    def _no_suporte(self, estado: str, contexto) -> bool:
        """True se a consulta está dentro do domínio observado do estado (guarda)."""
        dom = self.suporte.get(estado)
        if not dom:
            return True  # sem info de suporte: não bloqueia
        f = contexto.features
        TRet = contexto.TRet if contexto.TRet is not None else (
            (contexto.SP or 24.0) + (f.Erro_SP or 0.0))
        TExt = contexto.TExt if contexto.TExt is not None else TRet
        vals = {"TRet": TRet, "TExt": TExt,
                "n_norm": min(contexto.ocupacao.taxa_ocupacao, 1.0)}
        for feat, (lo, hi) in dom.items():
            v = vals.get(feat)
            if v is not None and not (lo <= v <= hi):
                return False
        return True

    def _features(self, contexto) -> List[float]:
        f = contexto.features
        TRet = contexto.TRet if contexto.TRet is not None else (
            (contexto.SP or 24.0) + (f.Erro_SP or 0.0))
        SP = contexto.SP if contexto.SP is not None else 24.0
        TExt = contexto.TExt if contexto.TExt is not None else TRet
        UR = contexto.UR if contexto.UR is not None else 50.0
        hora_sin, hora_cos, dow = _hora_sin_cos(contexto.timestamp)
        d = {
            "TRet": TRet, "TExt": TExt, "UR": UR, "SP": SP,
            "Erro_SP": f.Erro_SP or (TRet - SP), "Taxa_TRet": f.Taxa_TRet or 0.0,
            "n_norm": min(contexto.ocupacao.taxa_ocupacao, 1.0),
            "fase_cod": FASE_COD.get(contexto.ocupacao.fase_sessao.value, 0),
            "hora_sin": hora_sin, "hora_cos": hora_cos, "dow_num": dow,
        }
        return construir_features_cf(d)

    def prever_serie(self, estado: str, contexto, horizontes: List[int]) -> Dict[int, float]:
        # Guarda de suporte: fora do domínio observado do estado ⇒ fallback físico
        # (evita extrapolação enviesada, ex.: "manter S0 com sala quente e cheia").
        if not self._no_suporte(estado, contexto):
            return {h: _rc_integrar(estado, contexto, h) for h in horizontes}
        X = [self._features(contexto)]
        modelos_estado = self.modelos.get(estado, {})
        out: Dict[int, float] = {}
        for h in horizontes:
            modelo = modelos_estado.get(h)
            if modelo is not None:
                out[h] = float(modelo.predict(X)[0])
            else:
                out[h] = _rc_integrar(estado, contexto, h)  # fallback físico
        return out
