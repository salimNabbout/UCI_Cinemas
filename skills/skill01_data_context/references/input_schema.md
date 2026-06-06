# Skill 01 — Esquema de Entrada (`LeituraBruta`)

Modelo: `common.schemas.LeituraBruta`. Aceita campos extras (`extra="allow"`) para
tolerar grandezas adicionais do PLC/historiador.

| Campo | Tipo | Obrig. | Unidade | Observação |
|-------|------|:------:|---------|------------|
| `timestamp` | str | ✅ | `YYYY-MM-DD HH:MM:SS` | momento da leitura |
| `sala_id` | str | ✅ | — | identificador da sala |
| `TRet` | float | ▲ | °C | temperatura de retorno (principal) |
| `TIns` | float | ▲ | °C | temperatura de insuflamento (principal) |
| `TExt` | float | — | °C | temperatura externa |
| `UR` | float | — | % | umidade relativa |
| `SP` | float | ▲ | °C | setpoint (principal) |
| `V1_C1..V3_C1` | float | — | V | tensões por fase C1 |
| `I1_C1..I3_C1` | float | — | A | correntes por fase C1 |
| `P_C1` / `Q_C1` / `S_C1` | float | — | kW / kVAr / kVA | potências C1 |
| `V1_C2..V3_C2` | float | — | V | tensões por fase C2 |
| `I1_C2..I3_C2` | float | — | A | correntes por fase C2 |
| `P_C2` / `Q_C2` / `S_C2` | float | — | kW / kVAr / kVA | potências C2 |
| `C1_ON` / `C2_ON` | bool | — | — | relés das condensadoras |
| `AUTO` | bool | — | — | modo automático habilitado |
| `PERMISSAO_GERAL` | bool | — | — | permissão geral de operação |
| `ALARME_CRITICO` | bool | — | — | alarme crítico ativo |
| `amostra_anterior` | LeituraBruta | — | — | leitura anterior (para taxas) |
| `intervalo_anterior_s` | float | — | s | Δt até a amostra anterior |
| `partidas_C1_h` / `partidas_C2_h` | int | — | — | partidas na última hora |
| `tempo_C1_ligada_s` / `tempo_C1_desligada_s` | float | — | s | temporização C1 |
| `tempo_C2_ligada_s` / `tempo_C2_desligada_s` | float | — | s | temporização C2 |
| `tempo_estado_atual_s` | float | — | s | tempo no estado atual |
| `transicoes_estado_h` | int | — | — | transições de estado na última hora |

▲ = "principal": se ausente ou fora de faixa, `dados_validos=False`.

## Faixas físicas plausíveis (parametrizáveis)

| Grandeza | Mín | Máx |
|----------|----:|----:|
| TRet | 10 | 45 |
| TIns | 5 | 35 |
| TExt | 0 | 50 |
| UR | 10 | 100 |
| SP | 16 | 30 |
| Tensão/fase | 150 | 480 |
| Corrente/fase | 0 | 200 |
