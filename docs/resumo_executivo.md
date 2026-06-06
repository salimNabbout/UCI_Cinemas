# Resumo Executivo — IA Supervisória para HVAC de Salas de Cinema

**Projeto:** camada de Inteligência Artificial que otimiza climatização, energia e
manutenção das salas, **sem substituir nem comprometer** o sistema de controle atual.
**Local:** salas com 1 evaporadora e 2 condensadoras (C1 menor; **C2 ≈ 2× C1**),
controladas pelo PLC IDEC FT2J.

---

## 1. O problema

O controle atual é **reativo**: liga/desliga as condensadoras comparando a temperatura
ao setpoint, sem prever o que vai acontecer nem considerar a **lotação da sala**. Isso gera:

- **Desconforto** em sessões cheias (a sala esquenta mais rápido do que o controle reage).
- **Desperdício de energia** (capacidade ligada na hora errada; sobre-resfriamento).
- **Desgaste dos equipamentos** por liga/desliga excessivo (ciclagem), sobretudo da C2.
- **Manutenção corretiva** (falhas percebidas tarde) em vez de preventiva.

## 2. A solução

Uma **camada de IA supervisória** que observa a sala, **prevê** o comportamento térmico
e energético, **diagnostica** falhas e **recomenda** o melhor modo de operação — enquanto
o **PLC continua no comando e na segurança**.

> A IA **sugere**; o **PLC decide e aciona**. A IA nunca liga um contator. Se a IA falhar,
> ficar indisponível ou recomendar algo inseguro, o PLC simplesmente segue operando sozinho.

## 3. Como funciona (em uma frase por etapa)

1. **Lê** sensores, medidores elétricos e a **bilheteria/ocupação** da sessão.
2. **Estima** quantas pessoas há na sala (carga térmica real).
3. **Prevê** a temperatura e o consumo nos próximos 5 a 60 minutos para cada modo.
4. **Diagnostica** falhas térmicas e elétricas (20 regras + análise combinada).
5. **Escolhe** o modo de menor custo (conforto × energia × desgaste × manutenção).
6. **Recomenda** ao PLC, com **justificativa auditável** — e **bloqueia** se houver risco.

## 4. Segurança (o ponto mais importante)

- O **PLC FT2J permanece a única autoridade** sobre as saídas físicas e a segurança.
- A IA só escreve **recomendações**; o PLC as aplica **somente** se passarem por todos os
  intertravamentos (tempos mínimos, anti-ciclagem, alarme, permissões, falha elétrica).
- **Watchdog**: se a IA travar ou atrasar, o PLC volta sozinho ao controle base.
- **Defesa em profundidade**: a segurança não depende de um único componente.
- **14 testes de aceitação** (T01–T14) cobrem cada cenário de falha antes de operar.

## 5. Benefícios esperados (metas — a confirmar na fase de sombra)

| Dimensão | Hipótese de ganho | Como será medido |
|----------|-------------------|------------------|
| Conforto | mais tempo dentro de ±0,5 °C do setpoint; menos picos em sessões cheias | % do tempo na faixa; eventos de saturação |
| Energia | redução de consumo sem perder conforto (evitar capacidade na hora errada) | kWh/dia em condições comparáveis (antes × depois) |
| Vida útil | **menos ciclagem da C2** (a mais cara e crítica) | partidas/h de C2; transições/h |
| Manutenção | de corretiva para **preditiva** (falhas detectadas cedo) | diagnósticos antecipados; indisponibilidade |

> Importante: os ganhos serão **quantificados com dados reais** na etapa de sombra (sem
> atuar), comparando "o que a IA recomendaria" com a operação atual. Nada é prometido sem
> medição.

## 6. Evidências de validação até aqui

O sistema foi construído e **testado de ponta a ponta** com dados sintéticos realistas:

- **Previsão térmica** muito acima do modelo físico simples: erro médio de **0,13 °C a
  15 min** (meta do projeto: ≤ 0,5 °C). Em 60 min, o ganho chega a +84%.
- **Modelos por modo de operação** (contrafactuais) que respondem "o que acontece se eu
  mantiver este modo?" — com salvaguarda automática contra previsões pouco confiáveis.
- **71 testes automatizados** e **6 validadores de contrato** garantindo robustez.
- **Diagnóstico (FDD)** com 20 regras: detecta baixa capacidade, baixa vazão, problemas
  elétricos, ciclagem, overshoot e degradação progressiva — distinguindo **falha real** de
  **carga ambiental/lotação alta** (evita alarme falso).

## 7. Arquitetura em um relance

```
Sensores + Medidores + Bilheteria
            │
            ▼
   [ IA Supervisória ]  ── recomendação AI_* ──►  [ PLC FT2J ]  ──►  Condensadoras C1/C2
   prevê · diagnostica · otimiza · explica        decide e aciona (segurança)
            │
            ▼
   Historiador (auditoria) ──►  Dashboard + Re-treino contínuo
```

Composta por um **Agente Orquestrador** e **6 módulos especializados** (aquisição,
ocupação, predição, diagnóstico, otimização, supervisão). Roda em **servidor local/edge**,
**sem depender de internet**.

## 8. Implantação de baixo risco (4 etapas)

| Etapa | O que acontece | Risco |
|-------|----------------|:-----:|
| **0. Bancada** | testes sem potência; valida comunicação e segurança | nulo |
| **1. Sombra** (≥30 dias) | IA só observa e registra; **não atua**; coleta a linha de base | nulo |
| **2. Assistido** | IA sugere; **operador confirma** as trocas | baixo |
| **3. Automático supervisionado** | IA atua com todos os intertravamentos; operador monitora | controlado |

Avanço de etapa só com checklist 100% e critérios de **Go/No-Go** atendidos.

## 9. Status atual

- ✅ Sistema **completo e testado** (arquitetura, predição, diagnóstico, otimização,
  segurança, ingestão de dados reais, historização, dashboard e guia de comissionamento).
- ⏳ Pendente apenas o que **depende da instalação**: conectar dados reais e calibrar.

## 10. Recursos necessários

- **Rede/automação:** Modbus/TCP (ou OPC-UA) habilitado no FT2J; rede segregada; NTP.
- **Hardware:** um servidor local/edge modesto (a IA é leve; sem GPU; sem nuvem).
- **Dados:** acesso à bilheteria/ocupação e aos multimedidores das condensadoras.
- **Esforço:** programação dos intertravamentos no FT2J (guia pronto) + ~30 dias de sombra.

## 11. Riscos e mitigação

| Risco | Mitigação |
|-------|-----------|
| IA recomendar algo indevido | PLC valida tudo; rejeita e segue sozinho |
| IA indisponível | Watchdog → controle base automático |
| Previsão imprecisa em situação nova | Salvaguarda usa modelo físico; baixa confiança → não atua |
| Dados de sensor ruins | Validação de faixa; bloqueio automático em modo seguro |
| Falha elétrica em condensadora | Diagnóstico impede energizar a máquina afetada |

## 12. Decisão solicitada

Aprovar o **início da Etapa 1 (sombra)**: habilitar a comunicação com o FT2J e ligar a
IA em modo **somente-observação** por ~30 dias, para **quantificar os ganhos reais** sem
qualquer risco operacional — base para decidir a evolução para operação assistida e
automática.

---

### Anexo — Roteiro de slides sugerido

1. **Título** — IA Supervisória para HVAC de Cinema (otimização + manutenção preditiva)
2. **O problema** — controle reativo, ignora ocupação; desconforto, energia, desgaste
3. **A solução** — IA que prevê e recomenda; PLC continua no comando
4. **Segurança primeiro** — a IA sugere, o PLC decide; watchdog; 14 testes de aceitação
5. **Como funciona** — diagrama de 6 etapas (ler → prever → diagnosticar → otimizar → recomendar)
6. **Diferenciais** — considera lotação da sala; trata C2 como 2× C1; explica cada decisão
7. **Evidências** — previsão 0,13 °C/15 min; FDD 20 regras; 71 testes
8. **Benefícios e como mediremos** — conforto, energia, ciclagem, manutenção (metas)
9. **Implantação em 4 etapas** — sombra → assistido → automático (risco controlado)
10. **Status e recursos** — pronto; falta conectar dados reais; servidor local, sem nuvem
11. **Riscos e mitigação** — tabela
12. **Pedido de decisão** — aprovar Etapa 1 (sombra, 30 dias, risco nulo)
