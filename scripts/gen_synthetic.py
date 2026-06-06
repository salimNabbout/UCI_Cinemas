#!/usr/bin/env python3
"""
Gera o dataset sintético e salva em CSV.

    python scripts/gen_synthetic.py --dias 30 --seed 42 --saida data/synthetic.csv
    python scripts/gen_synthetic.py --degradar 0.2     # injeta degradação no fim
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from ml.synthetic import ParamsSinteticos, gerar  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--degradar", type=float, default=0.0,
                    help="fração final de dias com degradação (ex.: 0.2)")
    ap.add_argument("--saida", default="data/synthetic.csv")
    args = ap.parse_args()

    params = ParamsSinteticos(n_dias=args.dias, degradar_fracao_final=args.degradar)
    df = gerar(params, seed=args.seed)
    saida = _RAIZ / args.saida
    saida.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(saida, index=False)
    print(f"[OK] {len(df)} amostras ({args.dias} dias) -> {saida}")
    print(f"     estados: {df['estado'].value_counts().to_dict()}")
    print(f"     TRet medio={df['TRet'].mean():.2f}  P_total medio={df['P_total'].mean():.2f} kW")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
