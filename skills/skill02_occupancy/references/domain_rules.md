# Skill 02 — Regras de Domínio

## Hierarquia de fonte
medição direta (conf 0,9) > bilheteria (0,6) > agenda (0,3). A inferência térmica
ajusta o valor e marca a fonte como `estimativa_hibrida` quando atua.

## Fator de comparecimento (calibrável)
Base 0,85. Se houver `historico_comparecimento`, usa a média como prior.
Multiplicadores: dia da semana (fim de semana ↑), tipo de sessão (estreia/evento ↑).
Limitado a [0, 1].

## Curva de presença por fase
| Fase | Presença |
|------|---------:|
| sala_vazia / limpeza / manutenção | 0% |
| entrada_publico | 50% |
| inicio_sessao | 90% |
| sessao_em_andamento | 100% |
| saida_publico | 30% |

## Correção térmica
- TRet ↑ e UR ↑ juntos ⇒ ×1,10 (mais gente do que o prior).
- TRet ↓ e UR ↓ ⇒ ×0,90 (menos gente).
- Caso contrário ⇒ ×1,00. Medição direta nunca é corrigida.

## Suavização temporal
EMA: `n = α·n_novo + (1−α)·n_anterior` (α default 0,4) — evita saltos bruscos entre ciclos.

## Carga térmica
Pessoas geram carga **sensível** (calor) e **latente** (umidade ~⅓). A carga latente
cresce com a UR ambiente. Esses valores alimentam a predição (Skill 03) e a função
custo (Skill 05, penalidade de ocupação).

## Evolução recomendada
Substituir o fator fixo por regressão/árvore calibrada por sala e o EMA por filtro de
Kalman; manter o prior de bilheteria + correção térmica como modelo híbrido.
