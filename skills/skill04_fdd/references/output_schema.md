# Skill 04 — Esquema de Saída (`FDDOutput`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `diagnosticos` | list[Diagnostico] | falhas/sintomas detectados |
| `inferencias` | list[str] | diagnósticos fortes combinados |
| `health_score` | int 0–100 | saúde geral do sistema |
| `diagnostico_principal` | str | hipótese dominante |
| `risco_manutencao` | enum | baixo \| medio \| alto \| critico |

## `Diagnostico`
| Campo | Tipo | Descrição |
|-------|------|-----------|
| `codigo` | str | F01..F20 |
| `descricao` | str | nome do sintoma |
| `severidade` | enum | informativo..critico |
| `confianca` | float 0–1 | confiança da hipótese |
| `evidencias` | list[str] | valores que dispararam a regra |
| `diagnostico_provavel` | str | causa(s) provável(is) |
| `acao_recomendada` | str | ação de manutenção/controle |
| `bloqueia_atuacao` | bool | impede energizar a máquina afetada |

## Invariantes (verificadas em `scripts/validate_output.py`)
- `health_score ∈ [0,100]`; `confianca ∈ [0,1]`.
- Códigos no conjunto F01..F20.
- Diagnóstico elétrico (F05–F12) com severidade alta/crítica ⇒ `bloqueia_atuacao=True`
  para desbalanceamento/sobrecorrente.
- F17 presente **isolado** ⇒ deve constar inferência de "contexto ambiental".
