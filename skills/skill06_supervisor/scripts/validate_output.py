#!/usr/bin/env python3
"""Validador da saída final da Skill 06 (`SaidaFinal`). Uso: validate_output.py <arquivo.json | ->"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[3]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from common.schemas import SaidaFinal  # noqa: E402


def _carregar(origem: str) -> dict:
    if origem == "-":
        return json.load(sys.stdin)
    return json.loads(Path(origem).read_text(encoding="utf-8"))


def validar_dominio(out: SaidaFinal) -> list[str]:
    erros: list[str] = []
    cmd = out.comando_supervisorio
    if cmd.AI_REC_STATE not in (0, 1, 2, 3):
        erros.append(f"AI_REC_STATE inválido: {cmd.AI_REC_STATE}")
    if cmd.AI_REASON_CODE == 0:
        erros.append("AI_REASON_CODE não pode ser 0 (toda decisão é rastreável)")
    if not (0.0 <= cmd.AI_CONFIDENCE <= 1.0):
        erros.append(f"AI_CONFIDENCE fora de [0,1]: {cmd.AI_CONFIDENCE}")

    if out.pode_atuar:
        if not cmd.AI_ENABLE:
            erros.append("pode_atuar=True mas AI_ENABLE=false")
        if cmd.AI_VALID_UNTIL_SEC <= 0:
            erros.append("pode_atuar=True mas AI_VALID_UNTIL_SEC<=0")
        if not (100 <= cmd.AI_REASON_CODE < 600):
            erros.append(f"reason de atuação fora de 1xx–5xx: {cmd.AI_REASON_CODE}")
    else:
        if cmd.AI_ENABLE:
            erros.append("pode_atuar=False mas AI_ENABLE=true")
        if cmd.AI_VALID_UNTIL_SEC != 0:
            erros.append("pode_atuar=False mas AI_VALID_UNTIL_SEC!=0")
        if cmd.AI_BLOCK_REASON == 0:
            erros.append("pode_atuar=False mas AI_BLOCK_REASON=0")
        # bandas zeradas em bloqueio
        if any([cmd.AI_BANDA_C1, cmd.AI_BANDA_C2, cmd.AI_C2_ENTRY_OFFSET, cmd.AI_SP_OFFSET]):
            erros.append("bloqueio com bandas/offsets não-zerados")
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
        out = SaidaFinal.model_validate(bruto)
    except Exception as e:
        print("[FALHA-SCHEMA]", e, file=sys.stderr)
        return 1
    erros = validar_dominio(out)
    if erros:
        print("[FALHA-DOMINIO]", file=sys.stderr)
        for e in erros:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("[OK] saída final (Skill 06) válida (schema + domínio).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
