# Skill 03 — Esquema de Entrada (`PredicaoInput`)

| Campo | Tipo | Origem |
|-------|------|--------|
| `sala_id`, `timestamp` | str | leitura |
| `estado_atual` | enum S0..S3 | Skill 01 |
| `features` | `Features` | Skill 01 |
| `ocupacao` | `OcupacaoOutput` | Skill 02 |
| `TExt`, `TRet`, `SP`, `UR` | float? | leitura |
| `estados_bloqueados` | list[str] | PLC/Orquestrador (estados fisicamente indisponíveis) |
| `historico_recente` | list | historiador (feature de ML) |
| `baselines` | dict | store de baselines (feature de ML) |

## Features mínimas usadas pelo modelo físico
`TRet`, `TExt`, `UR`, `SP`, `DeltaT`, `taxa_ocupacao`. As demais features (taxas,
elétricas, histórico) tornam-se entradas do modelo de ML quando habilitado.
