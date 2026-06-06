# Skill 03 — Predição Térmica-Energética

**Nome técnico:** `hvac-thermal-energy-prediction-skill` · **Versão:** 1.0.0
**Responsabilidade única:** prever o comportamento térmico e energético futuro da
sala para **cada estado candidato** (S0..S3) nos horizontes 5/10/15/30/60 min.

## 1. Quando usar
Após Skill 01/02. Simula cenários futuros (não só o estado atual) para alimentar a
função custo da Skill 05.

## 2. Entradas (`PredicaoInput`)
`features` (Skill 01), `ocupacao` (Skill 02), `TExt/TRet/SP/UR`, `estados_bloqueados`
(fisicamente indisponíveis), `historico_recente`, `baselines`.

## 3. Saídas (`PredicaoOutput`)
`previsoes_por_estado{S0..S3}` com `TRet_{5,10,15,30,60}min`, `P_total_15min_kW`,
`energia_30min_kWh`, `DeltaT_15min`, `tempo_para_SP_min`, `risco_overshoot`,
`risco_saturacao`, `acionavel`; `confianca_modelo`, `limites_modelo`, `alertas_predicao`.

## 4. Modelo
Físico de 1ª ordem (RC), passo de 1 min, parâmetros em `config.termico`:
```
TRet_{t+1} = TRet_t + k_ext·(TExt−TRet) + q_pessoas·n_norm + q_ur·ur_norm
             − cooling_por_capacidade·Capacidade(estado)
```
Respeita `Capacidade(S3) ≥ S2 ≥ S1 ≥ S0`. Riscos calibrados por **sigmoide**
(overshoot pelo mínimo da série; saturação pelo TRet 15 min). Energia = potência do
estado × tempo.

## 5. Extensão para ML
Passe `preditor_ml` com `prever_serie(estado, contexto, horizontes)` ao construir a
Skill: substitui os pontos de horizonte por previsões de ML (LightGBM/XGBoost/ARX),
mantendo o mesmo contrato. **Validação walk-forward obrigatória** (sem split aleatório,
sem vazamento de dados futuros). Meta: MAE TRet 15 min ≤ 0,5 °C.

## 6. Garantias
1. Saída válida contra `PredicaoOutput` (`scripts/validate_output.py`).
2. `risco_* ∈ [0,1]`; energia ≥ 0; previsões para os 4 estados.
3. Estado em `estados_bloqueados` ⇒ `acionavel=False`.
4. Sem confiança suficiente ⇒ `confianca_modelo` baixa + motivo. Sem efeito no PLC.

## 7. Validar
```bash
python skills/skill03_prediction/scripts/validate_output.py saida_pred.json
```
