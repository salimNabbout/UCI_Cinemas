#!/usr/bin/env python3
"""
Validador da saída da Skill 01 (hvac-data-context-skill).

Uso:
    python validate_output.py caminho/para/saida.json
    cat saida.json | python validate_output.py -

Valida em duas camadas:
  1. Schema (Pydantic ContextoOutput) — tipos, enums, campos obrigatórios.
  2. Regras de domínio — invariantes que o schema não captura.

Sai com código 0 se válido, 1 se inválido. Imprime relatório legível.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Permite rodar o script diretamente, encontrando o pacote raiz do projeto.
_RAIZ = Path(__file__).resolve().parents[3]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from common.schemas import ContextoOutput, QualidadeDados  # noqa: E402


def _carregar(origem: str) -> dict:
    if origem == "-":
        return json.load(sys.stdin)
    return json.loads(Path(origem).read_text(encoding="utf-8"))


def validar_dominio(out: ContextoOutput) -> list[str]:
    """Invariantes de domínio além do schema."""
    erros: list[str] = []

    # Coerência: dados_validos=True não pode coexistir com sensor principal inválido.
    principais = {"TRet", "TIns", "SP"}
    principais_invalidos = principais.intersection(out.sensores_invalidos)
    if out.dados_validos and principais_invalidos:
        erros.append(
            f"dados_validos=True com sensores principais inválidos: {sorted(principais_invalidos)}"
        )
    if not out.dados_validos and not out.bloqueios:
        erros.append("dados_validos=False mas lista de bloqueios vazia (sem justificativa)")

    # Coerência: qualidade ruim deveria refletir invalidez ou bloqueios.
    if out.qualidade_dados == QualidadeDados.RUIM and out.dados_validos and not principais_invalidos:
        erros.append("qualidade_dados='ruim' mas dados_validos=True sem sensores principais inválidos")

    # Erro_abs_SP deve ser |Erro_SP|.
    f = out.features
    if abs(f.Erro_abs_SP - abs(f.Erro_SP)) > 1e-6:
        erros.append(f"Erro_abs_SP ({f.Erro_abs_SP}) != |Erro_SP| ({abs(f.Erro_SP)})")

    # Potência total e índice de eficiência não podem ser negativos.
    if f.P_total_kW < 0:
        erros.append(f"P_total_kW negativo: {f.P_total_kW}")
    if f.Indice_Efic is not None and f.P_total_kW == 0 and f.Indice_Efic != 0:
        erros.append("Indice_Efic definido com P_total_kW=0 (indefinido)")

    # Fatores de potência fisicamente plausíveis (0..1.05 com folga de medição).
    for nome in ("FP_C1", "FP_C2", "FP_total"):
        v = getattr(f, nome)
        if v is not None and not (0.0 <= v <= 1.05):
            erros.append(f"{nome} fora de [0,1.05]: {v}")

    return erros


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("uso: validate_output.py <arquivo.json | ->", file=sys.stderr)
        return 2
    try:
        bruto = _carregar(argv[1])
    except (OSError, json.JSONDecodeError) as e:
        print(f"[ERRO] não foi possível ler/parsear JSON: {e}", file=sys.stderr)
        return 1

    try:
        out = ContextoOutput.model_validate(bruto)
    except Exception as e:  # pydantic.ValidationError
        print("[FALHA-SCHEMA] saída não bate com ContextoOutput:", file=sys.stderr)
        print(e, file=sys.stderr)
        return 1

    erros = validar_dominio(out)
    if erros:
        print("[FALHA-DOMINIO] invariantes violadas:", file=sys.stderr)
        for e in erros:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print("[OK] saída da Skill 01 válida (schema + domínio).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
