#!/usr/bin/env python3
"""
Utilitário do historiador (SQLite).

    python scripts/historian.py report --db data/historico.db
    python scripts/historian.py export --db data/historico.db --saida data/hist_export.csv --capacidade 180
    python scripts/historian.py prune  --db data/historico.db --raw-dias 30 --agg-dias 365
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from persistence import SQLiteHistoriador  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("report"); pr.add_argument("--db", default="data/historico.db")
    pe = sub.add_parser("export")
    pe.add_argument("--db", default="data/historico.db")
    pe.add_argument("--saida", default="data/hist_export.csv")
    pe.add_argument("--capacidade", type=int, required=True)
    pe.add_argument("--sala")
    pe.add_argument("--desde"); pe.add_argument("--ate")
    pp = sub.add_parser("prune")
    pp.add_argument("--db", default="data/historico.db")
    pp.add_argument("--raw-dias", type=int, default=30)
    pp.add_argument("--agg-dias", type=int, default=365)
    args = ap.parse_args()

    h = SQLiteHistoriador(args.db)
    try:
        if args.cmd == "report":
            print(json.dumps(h.contar(), indent=2, ensure_ascii=False))
        elif args.cmd == "export":
            n = h.exportar_csv(args.saida, capacidade_sala=args.capacidade,
                               sala_id=args.sala, desde=args.desde, ate=args.ate)
            print(f"[OK] {n} linhas canônicas -> {args.saida}")
        elif args.cmd == "prune":
            print(json.dumps(h.podar(args.raw_dias, args.agg_dias), indent=2))
    finally:
        h.fechar()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
