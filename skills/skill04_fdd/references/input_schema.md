# Skill 04 — Esquema de Entrada (`FDDInput`)

| Campo | Tipo | Origem |
|-------|------|--------|
| `sala_id`, `timestamp` | str | leitura |
| `estado_atual` | enum S0..S3 | Skill 01 |
| `features` | `Features` | Skill 01 |
| `ocupacao` | `OcupacaoOutput` | Skill 02 |
| `C1_ON`, `C2_ON` | bool | leitura |
| `TExt`, `UR`, `TRet`, `SP` | float | leitura |
| `tempo_C1_ligada_s`, `tempo_C2_ligada_s` | float | leitura/PLC |
| `partidas_C1_h`, `partidas_C2_h` | int | contadores |
| `transicoes_estado_h` | int | contadores |
| `historico` | `JanelaHistorica` | historiador (10–15 min) |
| `baselines` | `Baselines`? | store de baselines |
| `indice_efic_dia` | float? | agregação do dia |
| `tempo_para_SP_atual_min` | float? | Skill 03 (estado atual) |

`JanelaHistorica.amostras[]` = `{timestamp, TRet, TIns, DeltaT, P_total_kW, Indice_Efic, estado}`.
`Baselines.segmentos` chaveado por `estado|binTExt|binUR|binOcup|binFase`.
