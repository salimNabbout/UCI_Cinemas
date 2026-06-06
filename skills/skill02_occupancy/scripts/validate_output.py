#!/usr/bin/env python3
"""Validador da saída da Skill 02 (Ocupação). Uso: validate_output.py <arquivo.json | ->"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[3]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from common.schemas import OcupacaoOutput  # noqa: E402


def _carregar(origem: str) -> dict:
    if origem == "-":
        return json.load(sys.stdin)
    return json.loads(Path(origem).read_text(encoding="utf-8"))


def validar_dominio(out: OcupacaoOutput) -> list[str]:
    erros: list[str] = []
    if out.N_pessoas_estimado < 0:
        erros.append(f"N_pessoas_estimado negativo: {out.N_pessoas_estimado}")
    if not (0.0 <= out.taxa_ocupacao <= 1.0):
        erros.append(f"taxa_ocupacao fora de [0,1]: {out.taxa_ocupacao}")
    if not (0.0 <= out.confianca_ocupacao <= 1.0):
        erros.append(f"confianca_ocupacao fora de [0,1]: {out.confianca_ocupacao}")
    c = out.carga_ocupacao
    for nome, v in (("carga_sensivel_relativa", c.carga_sensivel_relativa),
                    ("carga_latente_relativa", c.carga_latente_relativa)):
        if not (0.0 <= v <= 1.0):
            erros.append(f"{nome} fora de [0,1]: {v}")
    if c.impacto_previsto_UR < 0:
        erros.append(f"impacto_previsto_UR negativo: {c.impacto_previsto_UR}")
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
        out = OcupacaoOutput.model_validate(bruto)
    except Exception as e:
        print("[FALHA-SCHEMA]", e, file=sys.stderr)
        return 1
    erros = validar_dominio(out)
    if erros:
        print("[FALHA-DOMINIO]", file=sys.stderr)
        for e in erros:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("[OK] saída da Skill 02 válida (schema + domínio).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
