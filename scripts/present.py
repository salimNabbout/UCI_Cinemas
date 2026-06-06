#!/usr/bin/env python3
"""
Gera o deck de apresentação (HTML autocontido, offline).

    python scripts/present.py --saida data/apresentacao.html

Abra no navegador: setas ←/→ ou clique para navegar; Ctrl+P salva em PDF.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from presentation import gerar_deck  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default="data/apresentacao.html")
    args = ap.parse_args()
    saida = args.saida if Path(args.saida).is_absolute() else str(_RAIZ / args.saida)
    caminho = gerar_deck(saida, gerado_em=datetime.now().strftime("%Y-%m-%d"))
    print(f"[OK] apresentacao -> {caminho}")
    print("     abra no navegador (offline); setas navegam; Ctrl+P salva PDF.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
