# Agente Orquestrador — `hvac-agentic-orchestrator`

**Função:** coordenar as 6 Skills, controlar o fluxo, validar respostas intermediárias,
consolidar diagnósticos, selecionar a recomendação final e — **único componente
autorizado** — emitir comandos supervisórios ao PLC. **Nunca** comanda saídas físicas.

## Ciclo (a cada 60 s)

1. Ler PLC + medidores + bilheteria/ocupação + histórico.
2. **Skill 01** — Aquisição e Contexto.
3. Se dados/sensores inválidos ⇒ **bloquear** (modo seguro) e encerrar o ciclo.
4. **Skill 02** — Ocupação.
5. **Skill 03** — Predição térmica-energética (simula S0..S3 em 5/10/15/30/60 min).
6. **Skill 04** — FDD / diagnóstico.
7. **Skill 05** — Otimização (função custo por estado).
8. Pré-checar tempos mínimos da transição recomendada (PLC é a autoridade final).
9. **Skill 06** — Supervisão final + explicação (regras de bloqueio).
10. Validar schema + **endurecimento** (defesa em profundidade).
11. Escrever recomendação supervisória no PLC.
12. Registrar decisão (auditoria) e atualizar dashboard.

## Regras transversais

- Nenhuma Skill isolada emite comando final ao PLC.
- Erro crítico de Skill ⇒ bloqueio/degradação para modo seguro.
- Segurança > economia; conforto > economia (dentro da faixa de conforto).
- Diagnóstico elétrico crítico ⇒ não aumentar capacidade na máquina afetada.
- Baixa confiança ⇒ manter controle base do PLC.
- Ganho pequeno de troca ⇒ manter estado (anti-ciclagem).
- Recomendação sempre com `AI_VALID_UNTIL_SEC` e `AI_REASON_CODE`.

## Defesa em profundidade

Mesmo que a Skill 06 libere atuação, o Orquestrador revalida e **força modo seguro**
em hard-stops independentes: `ALARME_CRITICO`, tempo mínimo não cumprido, confiança
abaixo do mínimo. Assim, a segurança não depende de uma única Skill.

## Uso

```python
from orchestrator import Orquestrador
from orchestrator.plc_interface import MockPLC

plc = MockPLC(leitura)
orq = Orquestrador(plc=plc)
saida = orq.executar_ciclo(leitura)        # SaidaFinal validada
print(saida.comando_supervisorio)          # bloco AI_* enviado ao PLC
```
