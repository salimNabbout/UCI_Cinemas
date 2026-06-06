# Skill 03 — Regras de Domínio

## Simulação por estado
Para cada estado S0..S3, integra o modelo RC minuto a minuto por 60 min. A diferença
entre estados está na `Capacidade(estado)` (remoção de calor):
`S0=0, S1=1, S2=2, S3=3` (relativos, aprendíveis). Como C2 ≈ 2× C1, S2 resfria ~2×
mais que S1, e S3 ≈ S1+S2.

## Coerência física obrigatória
`Capacidade(S3) ≥ S2 ≥ S1 ≥ S0`. No mesmo horizonte e condição, maior capacidade ⇒
TRet menor (ou igual). O validador checa essa monotonicidade.

## Riscos (sigmoide calibrada)
- `risco_overshoot = σ(k·(SP − limite_overshoot − min TRet))` usando o mínimo da série.
- `risco_saturacao = σ(k·(TRet_15min − (SP + limite_saturacao)))`.
- `k` em `config.termico.k_sigmoide_risco`.

## Tempo para SP
Primeiro minuto em que `TRet ≤ SP`; se não atingir em 60 min, retorna 60.

## Energia
`energia_30min = potencia_do_estado × 0,5 h`. Potência do estado pela soma das
nominais das máquinas ligadas (C1 e/ou C2).

## Confiança
Base `config.termico.confianca_base` (0,60); −0,15 se faltarem TExt/TRet; ≥0,75 se um
modelo de ML estiver acoplado. Confiança baixa sinaliza ao Orquestrador para manter o
controle base do PLC.

## Anti-vazamento
O modelo só usa informação disponível no instante da decisão. Nenhuma feature usa
valores futuros. A validação de ML deve ser walk-forward (treino passado, teste futuro).
