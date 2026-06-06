"""
Montagem do dataset supervisionado e split walk-forward.

- FEATURES: lista única de features usada no treino E na inferência (anti-skew).
- `construir_features`: recebe um dict de grandezas e devolve o vetor de features
  na ordem canônica. Usado pelo treino (linhas do DataFrame) e pelo preditor (a
  partir do `PredicaoInput` da Skill 03).
- alvos multi-horizonte: TRet em t+{5,10,15,30,60} e P_total em t+15.
- walk-forward: treina em dias passados, testa no dia futuro (sem vazamento).
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Dict, Iterator, List, Tuple

import numpy as np
import pandas as pd

HORIZONTES = [5, 10, 15, 30, 60]

FEATURES: List[str] = [
    "TRet", "TIns", "TExt", "UR", "SP", "DeltaT", "Erro_SP", "Taxa_TRet",
    "P_total", "cap", "n_norm", "fase_cod", "hora_sin", "hora_cos", "dow_num",
]

# Features EXÓGENAS para os modelos contrafactuais por estado: dependem apenas de
# condições conhecidas no instante da decisão e NÃO do estado escolhido (sem cap,
# P_total, TIns ou DeltaT, que são "saídas" do estado atual). Assim o efeito do
# estado é capturado pelo PRÓPRIO modelo (um por estado), não por uma feature.
FEATURES_CF: List[str] = [
    "TRet", "TExt", "UR", "SP", "Erro_SP", "Taxa_TRet",
    "n_norm", "fase_cod", "hora_sin", "hora_cos", "dow_num",
]

DOW_NUM = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3,
           "sexta": 4, "sabado": 5, "domingo": 6}
FASE_COD = {"sala_vazia": 0, "entrada_publico": 1, "inicio_sessao": 2,
            "sessao_em_andamento": 3, "saida_publico": 4, "limpeza": 5, "manutencao": 6}


def construir_features(d: Dict) -> List[float]:
    """Vetor de features na ordem de FEATURES, a partir de um dict de grandezas."""
    return [
        float(d["TRet"]), float(d["TIns"]), float(d["TExt"]), float(d["UR"]),
        float(d["SP"]), float(d["DeltaT"]), float(d["Erro_SP"]), float(d["Taxa_TRet"]),
        float(d["P_total"]), float(d["cap"]), float(d["n_norm"]), float(d["fase_cod"]),
        float(d["hora_sin"]), float(d["hora_cos"]), float(d["dow_num"]),
    ]


def construir_features_cf(d: Dict) -> List[float]:
    """Vetor de features EXÓGENAS (ordem de FEATURES_CF) para modelos por estado."""
    return [
        float(d["TRet"]), float(d["TExt"]), float(d["UR"]), float(d["SP"]),
        float(d["Erro_SP"]), float(d["Taxa_TRet"]), float(d["n_norm"]),
        float(d["fase_cod"]), float(d["hora_sin"]), float(d["hora_cos"]),
        float(d["dow_num"]),
    ]


def _hora_sin_cos(minuto_dia: int) -> Tuple[float, float]:
    ang = 2 * math.pi * (minuto_dia / 1440.0)
    return math.sin(ang), math.cos(ang)


def montar_supervisionado(df: pd.DataFrame) -> pd.DataFrame:
    """Adiciona colunas de features derivadas e alvos futuros; remove caudas com NaN."""
    out = df.copy()
    out["n_norm"] = out["taxa_ocupacao"].clip(upper=1.0)
    out["fase_cod"] = out["fase"].map(FASE_COD).fillna(0).astype(float)
    out["dow_num"] = out["dow"].map(DOW_NUM).fillna(0).astype(float)
    sc = out["minuto_dia"].apply(_hora_sin_cos)
    out["hora_sin"] = [s for s, _ in sc]
    out["hora_cos"] = [c for _, c in sc]

    # Alvos futuros (shift negativo = futuro). A série é contínua no tempo.
    for h in HORIZONTES:
        out[f"y_TRet_{h}"] = out["TRet"].shift(-h)
    out["y_P_15"] = out["P_total"].shift(-15)

    out = out.dropna(subset=[f"y_TRet_{h}" for h in HORIZONTES] + ["y_P_15"])
    return out.reset_index(drop=True)


def matriz_features(df: pd.DataFrame) -> np.ndarray:
    return df[FEATURES].to_numpy(dtype=float)


def matriz_features_cf(df: pd.DataFrame) -> np.ndarray:
    return df[FEATURES_CF].to_numpy(dtype=float)


def passos_estado_constante(df: pd.DataFrame) -> np.ndarray:
    """
    Para cada linha i, k = nº de minutos à frente em que o estado permanece igual
    (estado[i]==...==estado[i+k]). A série é contínua no tempo (minutos consecutivos),
    então janelas que cruzam a meia-noite são válidas. O(n), varrendo de trás p/ frente.
    Uma linha qualifica p/ horizonte h (estado mantido) se k >= h.
    """
    estado = df["estado"].to_numpy()
    n = len(estado)
    k = np.zeros(n, dtype=int)
    for i in range(n - 2, -1, -1):
        k[i] = k[i + 1] + 1 if estado[i] == estado[i + 1] else 0
    return k


def walk_forward(df: pd.DataFrame, min_dias_treino: int = 7
                 ) -> Iterator[Tuple[pd.DataFrame, pd.DataFrame, int]]:
    """
    Gera (treino, teste, dia_teste): treina em [0..k], testa no dia k+1.
    Janela EXPANSIVA. Garante teste sempre no futuro do treino (sem vazamento).
    """
    dias = sorted(df["dia"].unique())
    for i in range(min_dias_treino, len(dias)):
        dia_teste = dias[i]
        treino = df[df["dia"] < dia_teste]
        teste = df[df["dia"] == dia_teste]
        if len(treino) and len(teste):
            yield treino, teste, int(dia_teste)
