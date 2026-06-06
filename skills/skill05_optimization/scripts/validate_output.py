#!/usr/bin/env python3
"""Validador da saída da Skill 05 (Otimização). Uso: validate_output.py <arquivo.json | ->"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[3]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from common.schemas import OtimizacaoOutput  # noqa: E402

ESTADOS = {"S0", "S1", "S2", "S3"}


def _carregar(origem: str) -> dict:
    if origem == "-":
        return json.load(sys.stdin)
    return json.loads(Path(origem).read_text(encoding="utf-8"))


def validar_dominio(out: OtimizacaoOutput) -> list[str]:
    erros: list[str] = []
    if not (0.0 <= out.confianca_otimizacao <= 1.0):
        erros.append(f"confianca_otimizacao fora de [0,1]: {out.confianca_otimizacao}")
    faltando = ESTADOS - set(out.custos)
    if faltando:
        erros.append(f"custos faltando para: {sorted(faltando)}")
    for nome in ("banda_C1", "banda_C2", "c2_entry_offset", "sp_offset"):
        v = getattr(out, nome)
        if not math.isfinite(v):
            erros.append(f"{nome} não finito: {v}")
    if out.banda_C1 < 0 or out.banda_C2 < 0 or out.c2_entry_offset < 0:
        erros.append("banda/offset negativo")
    return erros


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("uso: validate_output.py <arquivo.json | ->", file=sys.stderr)
        return 2
    try:
        bruto = _carregar(argv[1])
    except (OSError, json.JSONDecodeError) as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        return 1
    try:
        out = OtimizacaoOutput.model_validate(bruto)
    except Exception as e:
        print("[FALHA-SCHEMA]", e, file=sys.stderr)
        return 1
    erros = validar_dominio(out)
    if erros:
        print("[FALHA-DOMINIO]", file=sys.stderr)
        for e in erros:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("[OK] saída da Skill 05 válida (schema + domínio).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
