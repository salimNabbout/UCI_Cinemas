#!/usr/bin/env python3
"""
Ingesta um CSV bruto do sistema real → CSV canônico (pronto p/ baselines/treino).

    python scripts/ingest_csv.py --entrada bruto.csv \
        --mapping ingestion/config/mapping.example.json --saida data/real.csv

Depois:
    python scripts/build_baselines.py --entrada data/real.csv
    python scripts/train_models.py    --entrada data/real.csv
    python scripts/train_cf_models.py --entrada data/real.csv
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from ingestion.csv_adapter import ingest_csv  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", required=True, help="CSV bruto do sistema real")
    ap.add_argument("--mapping", default="ingestion/config/mapping.example.json")
    ap.add_argument("--saida", default="data/real.csv")
    args = ap.parse_args()

    df, rel = ingest_csv(str(_RAIZ / args.entrada) if not Path(args.entrada).is_absolute()
                         else args.entrada,
                         str(_RAIZ / args.mapping) if not Path(args.mapping).is_absolute()
                         else args.mapping)

    print("=== RELATORIO DE INGESTAO ===")
    print(json.dumps(rel, indent=2, ensure_ascii=False))
    if rel.get("colunas_requeridas_ausentes"):
        print("\n[ATENCAO] colunas requeridas ausentes — verifique o mapping.")

    saida = _RAIZ / args.saida if not Path(args.saida).is_absolute() else Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(saida, index=False)
    print(f"\n[OK] {len(df)} linhas canônicas -> {saida}")
    print(f"     colunas: {list(df.columns)}")
    return 0 if rel.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
