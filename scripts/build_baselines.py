#!/usr/bin/env python3
"""
Constrói baselines por segmento a partir do dataset e salva em JSON.

    python scripts/build_baselines.py --entrada data/synthetic.csv --saida models/baselines.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from ml.baselines import construir_baselines  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", default="data/synthetic.csv")
    ap.add_argument("--saida", default="models/baselines.json")
    args = ap.parse_args()

    df = pd.read_csv(_RAIZ / args.entrada)
    bl = construir_baselines(df)
    saida = _RAIZ / args.saida
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(bl.model_dump_json(indent=2), encoding="utf-8")
    print(f"[OK] {len(bl.segmentos)} segmentos -> {saida}")
    # amostra
    for chave in list(bl.segmentos)[:5]:
        s = bl.segmentos[chave]
        print(f"  {chave}: DeltaT={s.deltaT_medio:.1f} efic={s.indice_efic_medio} "
              f"ttSP={s.tempo_para_SP_medio_min:.0f}min n={s.n_amostras}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
