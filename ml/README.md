# Pipeline de ML — dados sintéticos, baselines e treino

Valida a **metodologia** (incl. validação walk-forward obrigatória) antes dos dados
reais. Tudo determinístico (seed).

## Fluxo

```
gen_synthetic ─► data/synthetic.csv ─┬─► build_baselines ─► models/baselines.json
                                     └─► train_models    ─► models/predictor.joblib
                                                              (+ .metrics.json)
```

```bash
python scripts/gen_synthetic.py --dias 30 --degradar 0.2   # gera dataset
python scripts/build_baselines.py                          # baselines por segmento
python scripts/train_models.py                             # treino walk-forward + metricas
python examples/run_ml_demo.py                             # Skill03 ML vs fisico no Orquestrador
```

## Componentes

| Módulo | Papel |
|--------|-------|
| `ml/synthetic.py` | simula ambiente, ocupação, controlador PLC (staging + tempos mínimos) e modelo térmico "verdadeiro" com ruído; degradação opcional |
| `ml/dataset.py` | features canônicas (anti-skew), alvos multi-horizonte, folds **walk-forward** |
| `ml/baselines.py` | baselines por `estado×TExt×UR×ocupação×fase` (DeltaT, efic, tempo→SP, prob. overshoot/saturação) |
| `ml/train.py` | treina TRet (5/10/15/30/60 min) + potência; métricas out-of-sample vs baseline físico |
| `ml/train_cf.py` | treina modelos **contrafactuais por estado** (janelas de estado constante) + guarda de suporte |
| `ml/predictor.py` | `MLPreditor` (global) e `CFPreditor` (contrafactual c/ fallback físico) → plugam na Skill 03 |

## Resultados de referência (30 dias sintéticos, 23 folds)

| Horizonte | MAE ML (°C) | MAE físico (°C) | ganho |
|----------:|------------:|----------------:|:-----:|
| 5 min | 0,08 | 0,16 | +49% |
| 15 min | **0,13** | 0,42 | +69% |
| 60 min | 0,22 | 1,34 | +84% |

Meta MAE TRet 15 min ≤ 0,5 °C: **atingida**. Potência t+15: MAPE ~21% (limitada pela
natureza discreta do staging — ver ressalvas).

## Ressalvas metodológicas (importantes)

1. **Contrafactual:** os alvos refletem a dinâmica *observada* sob o controle real.
   Ao prever "e se mantivéssemos o estado X", o `cap`/`P_total` são ajustados ao
   estado avaliado, mas o histórico pode conter trocas dentro do horizonte. Para
   rigor contrafactual: treinar **um modelo por estado** ou filtrar trechos de estado
   constante. O modelo físico RC continua sendo um bom complemento para extrapolação.
2. **Potência:** depende do estado discreto; MAPE alto a 15 min reflete trocas de
   staging. Alternativa: prever **energia integrada** condicionada ao estado mantido.
3. **Dados sintéticos ≠ realidade:** servem para validar o *pipeline*, não para
   deploy. Re-treinar e re-calibrar com dados da instalação.
4. **Sem vazamento:** `walk_forward` treina só no passado; nenhuma feature usa futuro.

## Modelos CONTRAFACTUAIS por estado (resolvem a ressalva #1)

`ml/train_cf.py` + `CFPreditor` treinam **um modelo por estado**, usando **apenas
janelas em que o estado ficou constante** ao longo do horizonte e **features
exógenas** (`FEATURES_CF`: TRet, TExt, UR, SP, Erro_SP, Taxa_TRet, ocupação, tempo —
nada que dependa do estado escolhido). Cada modelo responde corretamente "se eu
**mantiver** o estado X por h min, qual TRet?".

```bash
python scripts/train_cf_models.py        # -> models/predictor_cf.joblib
```

Acurácia (walk-forward, em janelas de estado constante) — ML-CF vs físico:

| estado | h=15 ML | h=15 físico | h=60 ML | h=60 físico |
|:------:|--------:|------------:|--------:|------------:|
| S1 | 0,14 | 0,29 | 0,21 | 0,86 |
| S2 | 0,15 | 0,60 | 0,23 | 1,89 |
| S3 | 0,19 | 0,97 | 0,46 | 3,63 |

### Dois achados (validação só possível com este pipeline)

1. **Modelo global não diferencia estados.** Como o PLC mantém TRet perto do SP, no
   histórico observado o estado atual quase não prediz TRet futuro → o ML global
   prevê ~o mesmo para S0..S3. Inadequado para *seleção* de estado (Skill 05).
2. **Modelo por estado sofre _covariate shift_.** Cada estado só fica constante sob
   suas condições típicas (S0 quando frio/vazio; S2/S3 quando quente/cheio).
   Consultado fora desse domínio (ex.: "manter S0 com sala quente e cheia"), o
   modelo **extrapola** e pode prever TRet de S0 menor que de S3 — fisicamente errado,
   levando a recomendações ruins.

### Guarda de suporte (mitigação implementada)

O `CFPreditor` guarda, por estado, o **domínio observado** (p2,5–p97,5 de TRet, TExt,
ocupação). Consulta fora do domínio ⇒ **fallback ao modelo físico RC**. Resultado:
dentro do suporte usa o ML (preciso); fora, usa a física (ordem monotônica correta
S0≥S1≥S2≥S3). No demo, isso troca uma recomendação errada (reduzir p/ S0) pela
correta (aumentar p/ S2) numa sala quente e cheia.

### Conclusão de engenharia

- **Seleção de estado (contrafactual):** modelo físico RC calibrado é o mais
  confiável; ML-CF agrega precisão **dentro do suporte**, com guarda + fallback.
- **Previsão da trajetória realizada e detecção de anomalia:** ML (global) é ótimo.
- Recomendado em produção: **híbrido** = física como espinha dorsal causal + ML-CF
  como correção onde há suporte. A guarda já implementa essa composição de forma segura.

## Integração

```python
from ml.predictor import CFPreditor          # contrafactual (recomendado p/ Skill 05)
from orchestrator import Orquestrador
pred = CFPreditor.carregar("models/predictor_cf.joblib")
orq = Orquestrador(preditor_ml=pred)          # Skill 03 usa o ML-CF (com fallback físico)
```
(`MLPreditor.carregar("models/predictor.joblib")` continua disponível para o modelo
global.) Baselines entram no ciclo via
`executar_ciclo(..., baselines=..., indice_efic_dia=...)` (habilita F19/F20 na Skill 04).
