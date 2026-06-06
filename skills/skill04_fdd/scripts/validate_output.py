#!/usr/bin/env python3
"""Validador da saída da Skill 04 (FDD). Uso: validate_output.py <arquivo.json | ->"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[3]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from common.schemas import FDDOutput, Severidade  # noqa: E402

CODIGOS_VALIDOS = {f"F{n:02d}" for n in range(1, 21)}
COD_ELETRICO_GRAVE = {"F05", "F06", "F07", "F08", "F09", "F10"}


def _carregar(origem: str) -> dict:
    if origem == "-":
        return json.load(sys.stdin)
    return json.loads(Path(origem).read_text(encoding="utf-8"))


def validar_dominio(out: FDDOutput) -> list[str]:
    erros: list[str] = []
    codigos = set()
    for d in out.diagnosticos:
        if d.codigo not in CODIGOS_VALIDOS:
            erros.append(f"codigo invalido: {d.codigo}")
        codigos.add(d.codigo)
        if not (0.0 <= d.confianca <= 1.0):
            erros.append(f"{d.codigo}: confianca fora de [0,1] ({d.confianca})")
        # Elétricos graves de desbalanceamento/sobrecorrente devem bloquear.
        if d.codigo in COD_ELETRICO_GRAVE and d.severidade in (Severidade.ALTO, Severidade.CRITICO):
            if not d.bloqueia_atuacao:
                erros.append(f"{d.codigo} grave deveria ter bloqueia_atuacao=True")
    if not (0 <= out.health_score <= 100):
        erros.append(f"health_score fora de [0,100]: {out.health_score}")
    # F17 isolado deve gerar inferência de contexto.
    falhas_reais = codigos - {"F17", "F18"}
    if "F17" in codigos and not falhas_reais:
        if not any("F17" in i for i in out.inferencias):
            erros.append("F17 isolado sem inferencia de contexto ambiental")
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
        out = FDDOutput.model_validate(bruto)
    except Exception as e:
        print("[FALHA-SCHEMA]", e, file=sys.stderr)
        return 1
    erros = validar_dominio(out)
    if erros:
        print("[FALHA-DOMINIO]", file=sys.stderr)
        for e in erros:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("[OK] saída da Skill 04 válida (schema + domínio).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
