#!/usr/bin/env python3
"""
Treina os modelos preditivos (walk-forward) e persiste o bundle.

    python scripts/train_models.py --entrada data/synthetic.csv --saida models/predictor.joblib
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import joblib
import pandas as pd

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from ml.train import imprimir_metricas, treinar  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", default="data/synthetic.csv")
    ap.add_argument("--saida", default="models/predictor.joblib")
    ap.add_argument("--min-dias-treino", type=int, default=7)
    args = ap.parse_args()

    df = pd.read_csv(_RAIZ / args.entrada)
    bundle = treinar(df, min_dias_treino=args.min_dias_treino)
    imprimir_metricas(bundle["metricas"])

    saida = _RAIZ / args.saida
    saida.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, saida)
    (saida.with_suffix(".metrics.json")).write_text(
        json.dumps(bundle["metricas"], indent=2), encoding="utf-8")
    print(f"\n[OK] modelo -> {saida}")
    print(f"[OK] metricas -> {saida.with_suffix('.metrics.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
