"""
Treino dos modelos preditivos com VALIDAÇÃO WALK-FORWARD (sem vazamento).

- Modelo B: TRet em t+{5,10,15,30,60} (um regressor por horizonte).
- Modelo C: P_total em t+15 (energia).
- Métricas out-of-sample (acumuladas nos folds): MAE/RMSE de TRet por horizonte e
  MAPE de potência. Compara o ML contra o baseline físico (RC default da Skill 03)
  para demonstrar ganho.
- Modelos finais treinados em TODO o histórico e persistidos para deploy.

Validação temporal é OBRIGATÓRIA: treina no passado, testa no futuro.
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from common.config import CONFIG_PADRAO
from ml.dataset import (
    FEATURES,
    HORIZONTES,
    matriz_features,
    montar_supervisionado,
    walk_forward,
)


def _novo_modelo() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=200, learning_rate=0.08, max_depth=4,
        l2_regularization=1.0, random_state=0)


def _fisico_batch(df: pd.DataFrame, h: int) -> np.ndarray:
    """Previsão do modelo físico RC (default) para TRet em t+h, estado mantido."""
    p = CONFIG_PADRAO.termico
    T = df["TRet"].to_numpy(dtype=float).copy()
    TExt = df["TExt"].to_numpy(dtype=float)
    cap = df["cap"].to_numpy(dtype=float)
    n_norm = df["n_norm"].to_numpy(dtype=float)
    ur_norm = (df["UR"].to_numpy(dtype=float) - 50.0) / 50.0
    for _ in range(h):
        T = (T + p.k_ext * (TExt - T) + p.q_pessoas * n_norm
             + p.q_ur * ur_norm - p.cooling_por_capacidade * cap)
    return T


def _metricas(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    err = y_pred - y_true
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    return {"MAE": round(mae, 4), "RMSE": round(rmse, 4)}


def _mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    mask = np.abs(y_true) > 1e-6
    if not mask.any():
        return float("nan")
    return round(float(np.mean(np.abs((y_pred[mask] - y_true[mask]) / y_true[mask])) * 100), 3)


def treinar(df_raw: pd.DataFrame, min_dias_treino: int = 7) -> dict:
    df = montar_supervisionado(df_raw)

    # Acumuladores out-of-sample por horizonte.
    acc = {h: {"y": [], "ml": [], "fis": []} for h in HORIZONTES}
    acc_pot = {"y": [], "ml": []}
    n_folds = 0

    for treino, teste, _dia in walk_forward(df, min_dias_treino):
        Xtr, Xte = matriz_features(treino), matriz_features(teste)
        n_folds += 1
        for h in HORIZONTES:
            m = _novo_modelo().fit(Xtr, treino[f"y_TRet_{h}"].to_numpy())
            acc[h]["y"].append(teste[f"y_TRet_{h}"].to_numpy())
            acc[h]["ml"].append(m.predict(Xte))
            acc[h]["fis"].append(_fisico_batch(teste, h))
        mp = _novo_modelo().fit(Xtr, treino["y_P_15"].to_numpy())
        acc_pot["y"].append(teste["y_P_15"].to_numpy())
        acc_pot["ml"].append(mp.predict(Xte))

    # Consolida métricas.
    metricas = {"n_folds": n_folds, "n_amostras": int(len(df)), "TRet": {}, "potencia": {}}
    for h in HORIZONTES:
        y = np.concatenate(acc[h]["y"])
        ml = np.concatenate(acc[h]["ml"])
        fis = np.concatenate(acc[h]["fis"])
        metricas["TRet"][h] = {"ml": _metricas(y, ml), "fisico": _metricas(y, fis)}
    yp = np.concatenate(acc_pot["y"])
    mlp = np.concatenate(acc_pot["ml"])
    metricas["potencia"]["15min"] = {"MAE_kW": _metricas(yp, mlp)["MAE"],
                                     "MAPE_pct": _mape(yp, mlp)}

    # Modelos finais (todo o histórico).
    X = matriz_features(df)
    modelos = {h: _novo_modelo().fit(X, df[f"y_TRet_{h}"].to_numpy()) for h in HORIZONTES}
    modelo_pot = _novo_modelo().fit(X, df["y_P_15"].to_numpy())

    return {
        "modelos_TRet": modelos,
        "modelo_potencia": modelo_pot,
        "features": FEATURES,
        "horizontes": HORIZONTES,
        "metricas": metricas,
        "info": {"tipo": "HistGradientBoostingRegressor",
                 "validacao": "walk-forward expansivo",
                 "alvo": "TRet futuro (dinamica observada) + P_total t+15"},
    }


def imprimir_metricas(metricas: dict) -> None:
    print(f"\nWalk-forward: {metricas['n_folds']} folds | {metricas['n_amostras']} amostras")
    print(f"{'Horizonte':>10} | {'MAE_ML':>8} {'RMSE_ML':>8} | {'MAE_fis':>8} {'RMSE_fis':>8} | ganho")
    print("-" * 66)
    for h in metricas["TRet"]:
        ml = metricas["TRet"][h]["ml"]
        fis = metricas["TRet"][h]["fisico"]
        ganho = (1 - ml["MAE"] / fis["MAE"]) * 100 if fis["MAE"] else 0
        print(f"{h:>8}min | {ml['MAE']:>8.3f} {ml['RMSE']:>8.3f} | "
              f"{fis['MAE']:>8.3f} {fis['RMSE']:>8.3f} | {ganho:>+5.1f}%")
    pot = metricas["potencia"]["15min"]
    print(f"\nPotencia t+15: MAE={pot['MAE_kW']:.3f} kW | MAPE={pot['MAPE_pct']:.2f}%")
    meta_ok = metricas["TRet"][15]["ml"]["MAE"] <= 0.5
    print(f"\nMeta MAE TRet 15min <= 0.5 C: {'ATINGIDA' if meta_ok else 'NAO atingida'} "
          f"(={metricas['TRet'][15]['ml']['MAE']:.3f})")
