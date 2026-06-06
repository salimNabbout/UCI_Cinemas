# Skill 01 — Regras de Domínio

## Identificação de estado

| C1_ON | C2_ON | Estado |
|:-----:|:-----:|:------:|
| false | false | S0 |
| true  | false | S1 |
| false | true  | S2 |
| true  | true  | S3 |

Fonte única de verdade: `common.config.RELES_PARA_ESTADO`.

## Tratamento elétrico de máquina desligada

Se a condensadora está **desligada** (`Cx_ON=false`) e a grandeza elétrica vem
`None`, ela é tratada como **0.0** (não há consumo). Se está **ligada**
(`Cx_ON=true`) e a grandeza vem `None`, ela permanece indefinida e gera aviso de
qualidade (`eletrica_Cx_indisponivel_com_Cx_ON`).

## Cálculo de taxas

`Taxa_X = (X_atual - X_anterior) / (intervalo_anterior_s / 60)`.
Sem `amostra_anterior` ou `intervalo_anterior_s` válido ⇒ taxa = `0.0`.

## Índice de eficiência

`Indice_Efic = 100 · DeltaT / P_total_kW`, **somente** quando `P_total_kW > 0`.
É um índice **relativo operacional** para comparação histórica e detecção de
degradação — **não** é o COP real do equipamento. Em S0 (sem consumo) fica `None`.

## Qualidade dos dados

| Condição | Qualidade |
|----------|-----------|
| algum sensor **principal** inválido | `ruim` |
| 1 sensor secundário inválido OU ≥1 aviso | `media` |
| nenhum problema | `boa` |

## Distinção entre C1 e C2

A Skill 01 **não** trata C1 e C2 como equivalentes: calcula médias,
desbalanceamentos e fatores de potência **separados por máquina**. Essa
separação é pré-requisito para a FDD (Skill 04) e para a função custo (Skill 05),
que penalizam C2 de forma mais rigorosa (capacidade ≈ 2× C1).

## O que esta Skill NÃO faz

- Não prevê estados futuros (Skill 03).
- Não classifica falhas (Skill 04).
- Não escolhe estado nem calcula custo (Skill 05).
- Não monta comando supervisório (Skill 06).
- Não escreve nada no PLC.
