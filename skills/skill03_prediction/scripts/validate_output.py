#!/usr/bin/env python3
"""Validador da saída da Skill 03 (Predição). Uso: validate_output.py <arquivo.json | ->"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[3]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from common.schemas import PredicaoOutput  # noqa: E402

ESTADOS = ["S0", "S1", "S2", "S3"]


def _carregar(origem: str) -> dict:
    if origem == "-":
        return json.load(sys.stdin)
    return json.loads(Path(origem).read_text(encoding="utf-8"))


def validar_dominio(out: PredicaoOutput) -> list[str]:
    erros: list[str] = []
    for e in ESTADOS:
        if e not in out.previsoes_por_estado:
            erros.append(f"falta previsao do estado {e}")
    for e, prev in out.previsoes_por_estado.items():
        if not (0.0 <= prev.risco_overshoot <= 1.0):
            erros.append(f"{e}: risco_overshoot fora de [0,1]")
        if not (0.0 <= prev.risco_saturacao <= 1.0):
            erros.append(f"{e}: risco_saturacao fora de [0,1]")
        if prev.energia_30min_kWh < 0:
            erros.append(f"{e}: energia negativa")
        if prev.P_total_15min_kW < 0:
            erros.append(f"{e}: potencia negativa")
    # Monotonicidade física em 15 min: TRet(S0) >= S1 >= S2 >= S3.
    p = out.previsoes_por_estado
    if all(e in p for e in ESTADOS):
        t = {e: p[e].TRet_15min for e in ESTADOS}
        if not (t["S0"] >= t["S1"] - 1e-6 >= t["S2"] - 1e-6 >= t["S3"] - 1e-6):
            erros.append(f"monotonicidade violada em 15min: {t}")
    if not (0.0 <= out.confianca_modelo <= 1.0):
        erros.append(f"confianca_modelo fora de [0,1]: {out.confianca_modelo}")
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
        out = PredicaoOutput.model_validate(bruto)
    except Exception as e:
        print("[FALHA-SCHEMA]", e, file=sys.stderr)
        return 1
    erros = validar_dominio(out)
    if erros:
        print("[FALHA-DOMINIO]", file=sys.stderr)
        for e in erros:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("[OK] saída da Skill 03 válida (schema + domínio).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
