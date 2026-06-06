# Skill 02 — Esquema de Entrada (`OcupacaoInput`)

| Campo | Tipo | Obrig. | Observação |
|-------|------|:------:|------------|
| `sala_id`, `timestamp` | str | ✅ | — |
| `capacidade_sala` | int | — | lotação máxima |
| `ingressos_vendidos` | int | — | prior de bilheteria |
| `N_pessoas_medido` | int? | — | sensor/contador (fonte preferida) |
| `horario_inicio_sessao` | "HH:MM" | — | para inferir fase |
| `horario_fim_sessao` | "HH:MM" | — | para inferir fase |
| `horario_atual` | "HH:MM" | — | para inferir fase |
| `dia_semana` | str | — | calibra fator |
| `tipo_sessao` | str | — | normal\|estreia\|infantil\|evento\|outro |
| `fase_sessao` | enum? | — | se ausente, é inferida |
| `TRet`, `UR` | float? | — | da leitura |
| `Taxa_TRet`, `Taxa_UR` | float | — | da Skill 01 (correção térmica) |
| `historico_comparecimento` | list[float] | — | frações históricas (calibra fator) |
| `N_pessoas_anterior` | int? | — | estimativa anterior (EMA) |
| `alpha_suavizacao` | float | — | peso EMA (default 0,4) |
| `minutos_pre_entrada` / `minutos_pos_saida` | int | — | janelas de fase |
