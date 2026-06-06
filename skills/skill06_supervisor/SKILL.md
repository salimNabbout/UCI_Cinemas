# Skill 06 — Supervisão Final e Explicação

**Nome técnico:** `hvac-supervisor-explanation-skill` · **Versão:** 0.2.0
**Responsabilidade única (SAFETY-CRITICAL):** consolidar tudo, aplicar restrições
finais, montar o **comando supervisório seguro** e gerar explicação rastreável.

## 1. Entradas (`SupervisaoInput`)
`contexto` (Skill 01), `ocupacao` (02), `previsoes` (03), `diagnosticos` (04),
`otimizacao` (05), `restricoes_plc` (`RestricoesPLC`).

## 2. Saídas (`SaidaFinal`)
Contrato completo: `estado_atual/recomendado`, `acao`, `pode_atuar`, `confianca`,
`previsoes`, `ocupacao`, `eficiencia`, `diagnosticos`, `restricoes`,
`comando_supervisorio` (bloco `AI_*`), `explicacao`.

## 3. Regras de bloqueio (modo seguro)
Bloqueia se: `ALARME_CRITICO`, `AUTO=0`, `PERMISSAO_GERAL=0`, sensores inválidos,
watchdog expirado, recomendação vencida, tempo mínimo não cumprido, confiança <
mínimo, diagnóstico elétrico crítico na máquina recomendada, ou Skill 05 bloqueou.
Em bloqueio: `AI_ENABLE=false`, recomenda **manter o estado atual**, `AI_VALID_UNTIL_SEC=0`,
`AI_BLOCK_REASON` preenchido.

## 4. Confiança consolidada
`0,5·média(pred, ocup, otim) + 0,5·min(pred, ocup, otim)` (limitada pelo elo mais
fraco). Abaixo de `config.confianca.geral` ⇒ bloqueio (605).

## 5. Comando supervisório
Bandas/offsets (`AI_BANDA_C1/C2`, `AI_C2_ENTRY_OFFSET`, `AI_SP_OFFSET`) aplicados só
quando `pode_atuar=True`. `AI_REASON_CODE` vem da Skill 05 (`reason_code_sugerido`).

## 6. Garantias
1. Saída válida contra `SaidaFinal` (`scripts/validate_output.py`).
2. `pode_atuar=False` ⇒ `AI_ENABLE=false`, `AI_VALID_UNTIL_SEC=0`, `AI_BLOCK_REASON≠0`.
3. `pode_atuar=True` ⇒ `AI_VALID_UNTIL_SEC>0` e reason de recomendação (1xx–5xx).
4. Toda saída tem reason code e explicação. Não escreve no PLC (isso é do Orquestrador).

## 7. Validar
```bash
python skills/skill06_supervisor/scripts/validate_output.py saida_final.json
```
