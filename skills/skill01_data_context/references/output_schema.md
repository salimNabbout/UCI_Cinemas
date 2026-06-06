# Skill 01 — Esquema de Saída (`ContextoOutput`)

Modelo: `common.schemas.ContextoOutput`.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `sala_id` | str | identificador da sala |
| `timestamp` | str | momento da leitura |
| `dados_validos` | bool | `False` ⇒ Orquestrador bloqueia recomendação |
| `sensores_invalidos` | list[str] | nomes dos sensores reprovados |
| `qualidade_dados` | enum | `boa` \| `media` \| `ruim` |
| `estado_atual` | enum | `S0` \| `S1` \| `S2` \| `S3` |
| `features` | objeto | features primárias (abaixo) |
| `bloqueios` | list[str] | motivos de bloqueio detectados |

## `features` (objeto `Features`, aceita extras)

| Feature | Unidade | Fórmula / origem |
|---------|---------|------------------|
| `DeltaT` | °C | `TRet - TIns` |
| `Erro_SP` | °C | `TRet - SP` |
| `Erro_abs_SP` | °C | `|TRet - SP|` |
| `P_total_kW` | kW | `P_C1 + P_C2` |
| `Q_total` | kVAr | `Q_C1 + Q_C2` |
| `S_total` | kVA | `S_C1 + S_C2` |
| `FP_C1` / `FP_C2` | — | `P/S` por máquina |
| `FP_total` | — | `P_total/S_total` |
| `Vmed_C1` / `Vmed_C2` | V | média das fases |
| `Imed_C1` / `Imed_C2` | A | média das fases |
| `Desbal_V_C1` / `Desbal_V_C2` | % | `max(|Vf−Vmed|)/Vmed·100` |
| `Desbal_I_C1` / `Desbal_I_C2` | % | `max(|If−Imed|)/Imed·100` |
| `Indice_Efic` | — | `100·DeltaT/P_total_kW` (relativo, NÃO é COP) |
| `Taxa_TRet` | °C/min | variação por minuto |
| `Taxa_TIns` | °C/min | variação por minuto |
| `Taxa_UR` | %/min | variação por minuto |
| `Lift_Ext_Ret` | °C | `TExt - TRet` |

## Invariantes garantidas (verificadas em `scripts/validate_output.py`)

- `Erro_abs_SP == |Erro_SP|`
- `P_total_kW >= 0`
- `FP_* ∈ [0, 1.05]`
- `dados_validos=False ⇒ len(bloqueios) >= 1`
- features dependentes de grandeza ausente ⇒ `None`/`0.0` (nunca inventadas)
