#!/usr/bin/env python3
"""
Gera o dashboard de auditoria (HTML autocontido) a partir do historiador.

    python scripts/dashboard.py --db data/historico.db --saida data/dashboard.html
    python scripts/dashboard.py --db data/historico.db --sala SALA_03 \
        --desde "2026-01-05 00:00:00" --ate "2026-01-12 00:00:00"

Abra o HTML em qualquer navegador (funciona offline; não requer servidor).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from dashboard import gerar_dashboard  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/historico.db")
    ap.add_argument("--saida", default="data/dashboard.html")
    ap.add_argument("--sala")
    ap.add_argument("--desde"); ap.add_argument("--ate")
    args = ap.parse_args()

    db = args.db if Path(args.db).is_absolute() else str(_RAIZ / args.db)
    saida = args.saida if Path(args.saida).is_absolute() else str(_RAIZ / args.saida)
    gerado = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    caminho = gerar_dashboard(db, saida, sala_id=args.sala, desde=args.desde,
                              ate=args.ate, gerado_em=gerado)
    print(f"[OK] dashboard -> {caminho}")
    print("     abra no navegador (offline, sem servidor).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
