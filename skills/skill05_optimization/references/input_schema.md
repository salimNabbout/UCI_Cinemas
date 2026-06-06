# Skill 05 — Esquema de Entrada (`OtimizacaoInput`)

| Campo | Tipo | Origem |
|-------|------|--------|
| `estado_atual` | enum S0..S3 | Skill 01 |
| `previsoes` | `PredicaoOutput` | Skill 03 |
| `diagnosticos` | list[`Diagnostico`] | Skill 04 |
| `features` | `Features` | Skill 01 |
| `ocupacao` | `OcupacaoOutput` | Skill 02 |
| `SP`, `UR`, `TExt` | float? | leitura |
| `restricoes_operacionais` | dict | Orquestrador/PLC |
