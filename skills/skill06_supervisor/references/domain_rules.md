# Skill 06 — Regras de Domínio

## Modo seguro (bloqueio)
Qualquer uma destas condições bloqueia a atuação (precedência na ordem em que
aparecem, definindo o `AI_BLOCK_REASON`):
1. `ALARME_CRITICO` → 600
2. `AUTO=0` → 608
3. `PERMISSAO_GERAL=0` → 609
4. sensores inválidos / `contexto.dados_validos=False` → 601
5. watchdog expirado → 604
6. recomendação vencida → 606
7. tempo mínimo não cumprido → 602
8. confiança < mínimo → 605
9. diagnóstico elétrico crítico na máquina recomendada → 603
10. Skill 05 sinalizou bloqueio → 603

Em bloqueio: recomenda **manter o estado atual**, `AI_ENABLE=false`,
`AI_VALID_UNTIL_SEC=0`, bandas/offsets zerados.

## Confiança consolidada
`0,5·média(pred, ocup, otim) + 0,5·min(pred, ocup, otim)`. O elo mais fraco pesa
metade — decisões só são liberadas quando todas as etapas têm confiança razoável.

## Comando supervisório
- `AI_REASON_CODE` = `reason_code_sugerido` da Skill 05 (quando atua).
- Bandas/offsets só quando `pode_atuar=True`.
- `AI_HEALTH_SCORE` e `AI_DIAG_CODE` espelham a FDD.

## Explicação
Texto objetivo respondendo: estado atual, ocupação, previsão multi-horizonte,
diagnóstico principal, recomendação + reason, confiança e validade. É a base do log
auditável e do painel do operador.

## Fronteira de segurança
A Skill 06 monta o comando, mas **não escreve no PLC**. O Orquestrador revalida e
pode forçar modo seguro (defesa em profundidade) antes de emitir.
