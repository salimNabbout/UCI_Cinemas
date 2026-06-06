# Skill 06 — Esquema de Entrada (`SupervisaoInput`)

| Campo | Tipo | Origem |
|-------|------|--------|
| `contexto` | `ContextoOutput` | Skill 01 |
| `ocupacao` | `OcupacaoOutput` | Skill 02 |
| `previsoes` | `PredicaoOutput` | Skill 03 |
| `diagnosticos` | `FDDOutput` | Skill 04 |
| `otimizacao` | `OtimizacaoOutput` | Skill 05 |
| `restricoes_plc` | `RestricoesPLC` | PLC/Orquestrador |

## `RestricoesPLC`
| Campo | Tipo | Descrição |
|-------|------|-----------|
| `AUTO` | bool | modo automático |
| `PERMISSAO_GERAL` | bool | permissão geral |
| `ALARME_CRITICO` | bool | alarme crítico |
| `sensores_validos` | bool | sensores principais válidos |
| `watchdog_ok` | bool | watchdog IA dentro do prazo |
| `tempo_minimo_ok` | bool | tempos mínimos da transição cumpridos |
| `recomendacao_vencida` | bool | última recomendação expirou |
