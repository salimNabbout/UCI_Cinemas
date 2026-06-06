# Skill 06 — Esquema de Saída (`SaidaFinal`)

Contrato final do sistema (também emitido pelo Orquestrador).

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `timestamp`, `sala_id` | str | identificação |
| `estado_atual` / `estado_recomendado` | enum | S0..S3 |
| `acao` | enum | manter\|trocar\|reduzir\|aumentar\|ajustar_banda\|ajustar_setpoint\|bloquear |
| `pode_atuar` | bool | se a recomendação está liberada |
| `confianca` | float 0–1 | confiança consolidada |
| `horizonte_decisao_min` | int | horizonte da decisão |
| `previsoes` | objeto | resumo da predição do estado recomendado |
| `ocupacao` | objeto | resumo de ocupação |
| `eficiencia` | objeto | DeltaT, P_total, Indice_Efic, vs histórico |
| `diagnosticos` | list | diagnósticos FDD |
| `restricoes` | objeto | flags + `motivos_bloqueio[]` |
| `comando_supervisorio` | objeto | bloco `AI_*` (ver abaixo) |
| `explicacao` | str | texto rastreável |

## `comando_supervisorio` (`AI_*`)
`AI_ENABLE, AI_REC_STATE(0..3), AI_SP_OFFSET, AI_BANDA_C1, AI_BANDA_C2,
AI_C2_ENTRY_OFFSET, AI_CONFIDENCE, AI_REASON_CODE, AI_VALID_UNTIL_SEC,
AI_BLOCK_REASON, AI_DIAG_CODE, AI_HEALTH_SCORE`.

## Invariantes (em `scripts/validate_output.py`)
- `pode_atuar=False` ⇒ `AI_ENABLE=false`, `AI_VALID_UNTIL_SEC=0`, `AI_BLOCK_REASON≠0`.
- `pode_atuar=True` ⇒ `AI_ENABLE=true`, `AI_VALID_UNTIL_SEC>0`, `AI_REASON_CODE` em 1xx–5xx.
- `AI_REC_STATE ∈ {0,1,2,3}`; `AI_CONFIDENCE, confianca ∈ [0,1]`; `AI_REASON_CODE≠0`.
