# Skill 03 — Esquema de Saída (`PredicaoOutput`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `previsoes_por_estado` | dict[str→PrevisaoEstado] | uma por estado S0..S3 |
| `confianca_modelo` | float 0–1 | confiança global |
| `limites_modelo` | list[str] | limitações conhecidas |
| `alertas_predicao` | list[str] | avisos (ex.: dados ausentes) |

## `PrevisaoEstado`
| Campo | Unidade | Descrição |
|-------|---------|-----------|
| `TRet_5min`..`TRet_60min` | °C | TRet previsto por horizonte |
| `P_total_15min_kW` | kW | potência média prevista no estado |
| `energia_30min_kWh` | kWh | energia prevista em 30 min |
| `DeltaT_15min` | °C | DeltaT previsto |
| `tempo_para_SP_min` | min | tempo até atingir SP (≤60) |
| `risco_overshoot` | 0–1 | prob. de cair abaixo de SP−limite |
| `risco_saturacao` | 0–1 | prob. de ficar acima de SP+limite |
| `acionavel` | bool | falso se estado bloqueado pelo PLC |

## Invariantes (em `scripts/validate_output.py`)
- `risco_overshoot, risco_saturacao ∈ [0,1]`.
- `energia_30min_kWh ≥ 0`; `P_total_15min_kW ≥ 0`.
- previsões presentes para S0, S1, S2 e S3.
- Ordenação física: `Capacidade(S3) ≥ S2 ≥ S1 ≥ S0` ⇒ TRet(S3) ≤ TRet(S2) ≤ TRet(S1) ≤ TRet(S0)
  no mesmo horizonte (sob mesmas condições).
