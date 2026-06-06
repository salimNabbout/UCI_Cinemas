"""
Treino de modelos CONTRAFACTUAIS por estado (resolve a limitação do modelo global).

Para cada estado S em {S0,S1,S2,S3} e horizonte h, treina um regressor usando
SOMENTE janelas em que o estado ficou constante de t a t+h (estado mantido) e
features EXÓGENAS (FEATURES_CF). Resultado: cada modelo responde "se eu mantiver S
por h minutos, qual TRet?", diferenciando corretamente os estados.

Cobertura baixa (poucas janelas constantes — típico de S3/h=60) ⇒ fallback ao
modelo físico RC para aquele (estado, horizonte). Validação walk-forward por estado.
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

from common.config import CAPACIDADE_RELATIVA
from ml.dataset import (
    FEATURES_CF,
    HORIZONTES,
    matriz_features_cf,
    montar_supervisionado,
    passos_estado_constante,
    walk_forward,
)
from ml.train import _fisico_batch, _metricas, _novo_modelo

ESTADOS = ["S0", "S1", "S2", "S3"]
# Features de "guarda de suporte": delimitam o regime em que cada estado foi
# observado. Consulta fora desse domínio ⇒ fallback físico (evita extrapolação).
GUARD_FEATS = ["TRet", "TExt", "n_norm"]


def treinar_cf(df_raw: pd.DataFrame, min_dias_treino: int = 7,
               min_amostras: int = 200) -> dict:
    sup = montar_supervisionado(df_raw).copy()
    sup["_k"] = passos_estado_constante(sup)

    modelos: Dict[str, Dict[int, object]] = {S: {} for S in ESTADOS}
    cobertura: Dict[str, Dict[int, int]] = {S: {} for S in ESTADOS}
    suporte: Dict[str, Dict[str, list]] = {S: {} for S in ESTADOS}
    metricas: Dict = {"TRet": {S: {} for S in ESTADOS}, "min_amostras": min_amostras}

    for S in ESTADOS:
        base = sup[sup["estado"] == S]
        # domínio observado (p2.5–p97.5) das features de guarda para este estado
        if len(base):
            suporte[S] = {f: [float(base[f].quantile(0.025)),
                              float(base[f].quantile(0.975))] for f in GUARD_FEATS}
        for h in HORIZONTES:
            sub = base[base["_k"] >= h]
            cobertura[S][h] = int(len(sub))
            if len(sub) < min_amostras:
                metricas["TRet"][S][h] = {"status": "fallback_fisico", "n": int(len(sub))}
                continue

            # walk-forward dentro do subconjunto (dias com janelas constantes).
            ys, mls, fis = [], [], []
            folds = 0
            for treino, teste, _dia in walk_forward(sub, min_dias_treino):
                Xtr, Xte = matriz_features_cf(treino), matriz_features_cf(teste)
                m = _novo_modelo().fit(Xtr, treino[f"y_TRet_{h}"].to_numpy())
                ys.append(teste[f"y_TRet_{h}"].to_numpy())
                mls.append(m.predict(Xte))
                fis.append(_fisico_batch(teste, h))
                folds += 1

            if folds:
                y, ml, f = np.concatenate(ys), np.concatenate(mls), np.concatenate(fis)
                metricas["TRet"][S][h] = {"status": "ok", "n": int(len(sub)), "folds": folds,
                                          "ml": _metricas(y, ml), "fisico": _metricas(y, f)}
            else:
                metricas["TRet"][S][h] = {"status": "sem_folds", "n": int(len(sub))}

            # modelo final no subconjunto completo
            modelos[S][h] = _novo_modelo().fit(
                matriz_features_cf(sub), sub[f"y_TRet_{h}"].to_numpy())

    return {
        "tipo": "contrafactual_por_estado",
        "features": FEATURES_CF,
        "horizontes": HORIZONTES,
        "modelos": modelos,
        "cobertura": cobertura,
        "suporte": suporte,
        "guard_feats": GUARD_FEATS,
        "metricas": metricas,
        "min_amostras": min_amostras,
        "info": {"validacao": "walk-forward por estado (janelas de estado constante)",
                 "fallback": "modelo fisico RC quando cobertura < min_amostras "
                             "OU consulta fora do dominio observado do estado (guarda de suporte)"},
    }


def imprimir_metricas_cf(bundle: dict) -> None:
    cob = bundle["cobertura"]
    met = bundle["metricas"]["TRet"]
    print(f"\nModelos contrafactuais por estado (min_amostras={bundle['min_amostras']})")
    print(f"{'estado':>6} {'h':>4} | {'n_janelas':>9} | {'MAE_ML':>7} {'MAE_fis':>7} | status")
    print("-" * 60)
    for S in ESTADOS:
        for h in bundle["horizontes"]:
            m = met[S][h]
            n = cob[S][h]
            if m.get("status") == "ok":
                print(f"{S:>6} {h:>3}m | {n:>9} | {m['ml']['MAE']:>7.3f} "
                      f"{m['fisico']['MAE']:>7.3f} | ok")
            else:
                print(f"{S:>6} {h:>3}m | {n:>9} | {'-':>7} {'-':>7} | {m.get('status')}")
