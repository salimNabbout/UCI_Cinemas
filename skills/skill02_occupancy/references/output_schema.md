# Skill 02 — Esquema de Saída (`OcupacaoOutput`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `N_pessoas_estimado` | int | pessoas estimadas (0..capacidade) |
| `taxa_ocupacao` | float 0–1 | N / capacidade |
| `fase_sessao` | enum | sala_vazia..manutencao |
| `confianca_ocupacao` | float 0–1 | confiança da estimativa |
| `fonte_estimativa` | enum | sensor_direto\|bilheteria\|agenda_sessao\|inferencia_termica\|estimativa_hibrida |
| `carga_ocupacao` | objeto | cargas térmicas relativas |

## `carga_ocupacao`
| Campo | Descrição |
|-------|-----------|
| `carga_sensivel_relativa` | ~ proporcional à taxa de ocupação |
| `carga_latente_relativa` | cresce com UR e ocupação |
| `impacto_previsto_UR` | pontos percentuais de UR estimados |

## Invariantes (em `scripts/validate_output.py`)
- `taxa_ocupacao ∈ [0,1]`, `confianca_ocupacao ∈ [0,1]`.
- `N_pessoas_estimado ≥ 0`.
- cargas relativas em `[0,1]` (impacto_UR ≥ 0).
