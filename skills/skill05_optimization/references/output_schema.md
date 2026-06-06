# Skill 05 — Esquema de Saída (`OtimizacaoOutput`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `estado_recomendado` | enum | S0..S3 |
| `acao` | enum | manter\|trocar\|reduzir\|aumentar\|bloquear |
| `custos` | dict[str→float] | J por estado (∞ = inviável) |
| `ganho_estimado` | float | custo_atual − custo_recomendado |
| `motivos` | list[str] | justificativa da decisão |
| `riscos` | list[str] | riscos considerados |
| `confianca_otimizacao` | float 0–1 | confiança da decisão |
| `reason_code_sugerido` | int? | reason mais específico (usado pela Skill 06) |
| `banda_C1` / `banda_C2` | float | histerese recomendada (°C) |
| `c2_entry_offset` | float | °C acima do SP p/ liberar C2 |
| `sp_offset` | float | offset de setpoint (pré-resfriamento) |

## Invariantes (em `scripts/validate_output.py`)
- `confianca_otimizacao ∈ [0,1]`.
- `custos` contém S0, S1, S2, S3.
- `estado_recomendado` ∈ {S0..S3}.
- bandas e offsets numéricos finitos; `banda_C2 ≥ banda_C1` recomendado.
