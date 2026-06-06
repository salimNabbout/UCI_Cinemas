# Guia de Comissionamento — PLC IDEC FT2J + IA Supervisória

Guia prático para colocar a IA agentica (Orquestrador + 6 Skills) em operação ao lado
do PLC **IDEC FT2J**, que controla o HVAC das salas de cinema.

> **Princípio inviolável:** o **PLC FT2J é a autoridade de segurança e o único que
> aciona saídas físicas** (contatores de C1/C2). A IA é camada **supervisória**:
> escreve apenas **recomendações** nas tags `AI_*`. O PLC decide **aceitar ou
> rejeitar** cada recomendação. Nenhuma falha, indisponibilidade ou recomendação
> inválida da IA pode comprometer o controle base nem a segurança.

Documentos relacionados: [`../ARQUITETURA.md`](../ARQUITETURA.md),
[`../ingestion/README.md`](../ingestion/README.md),
[`../ingestion/config/mapping.example.json`](../ingestion/config/mapping.example.json).

---

## 1. Escopo e pré-requisitos

| Item | Requisito |
|------|-----------|
| PLC | IDEC FT2J com porta Ethernet; **Modbus/TCP server** habilitado (ou OPC-UA) |
| Software de engenharia | Ambiente IDEC (WindLDR / Automation Organizer ou equivalente do FT2J) |
| Medição elétrica | Multimedidor por condensadora (V/I/P/Q/S por fase) acessível ao PLC ou à IA |
| Host da IA | Edge/servidor local ou supervisório com Python 3.10+ e rede ao PLC |
| Ocupação | Bilheteria (ingressos) e, se houver, contador de pessoas/CO₂ |
| Sincronismo | **NTP** em PLC e host da IA (timestamps coerentes — crítico para watchdog) |

A IA **não** precisa de internet para operar; recomenda-se rede isolada/segregada
entre IA e PLC (VLAN de automação).

---

## 2. Arquitetura de implantação

```
   ┌────────────┐   Modbus/TCP (ou OPC-UA)   ┌──────────────────────────────┐
   │  IDEC FT2J  │◄──────────── leitura ──────│  Host IA (edge/servidor)     │
   │  (controle) │                            │   Orquestrador + 6 Skills    │
   │  ladder/ST  │──── escrita AI_* ─────────►│   + ML (CFPreditor) + SQLite │
   └─────┬───────┘                            └──────────────────────────────┘
         │ saídas físicas (contatores C1/C2)         ▲
         ▼                                           │ bilheteria/ocupação
   condensadoras C1, C2                              └ historiador (auditoria)
```

- A IA **lê** o snapshot do PLC/medidores a cada ciclo (60 s) e amostra dados brutos
  a 5–10 s para historização.
- A IA **escreve** somente o bloco `AI_*` (recomendação supervisória).
- O PLC executa sua malha base **independente** da IA e aplica a recomendação só se
  ela passar por **todos** os intertravamentos (Seção 5).

---

## 3. Mapa de tags (contrato de integração)

Os endereços abaixo seguem o exemplo de
[`mapping.example.json`](../ingestion/config/mapping.example.json) — **ajuste aos
endereços reais do FT2J/medidor**. Tipos: `coil` (bit), `uint16`/`int16` (registro),
`float32` (2 registros, confirmar *word order*).

### 3.1 Leitura (PLC/medidor → IA)

| Grandeza | Tag exemplo | Tipo | Unidade |
|----------|-------------|------|---------|
| Temp. retorno / insuflamento / externa | TRet, TIns, TExt | float32 | °C |
| Umidade relativa | UR | float32 | % |
| Setpoint | SP | float32 | °C |
| Estado C1 / C2 | C1_ON, C2_ON | coil | bool |
| Potência ativa C1 / C2 | P_C1, P_C2 | float32 | kW (ou W + escala) |
| V/I por fase C1 e C2 | V1..V3, I1..I3 | float32 | V / A |
| Permissões | AUTO, PERMISSAO_GERAL, ALARME_CRITICO | coil | bool |
| Temporizações | tempo_C1_ligada_s, tempo_C2_desligada_s, … | uint16 | s |
| Contadores | partidas_C1_h, partidas_C2_h, transicoes_h | uint16 | — |
| Ocupação (se disponível) | N_pessoas | uint16 | — |

### 3.2 Escrita (IA → PLC) — bloco `AI_*` (recomendação)

| Tag | Tipo | Significado |
|-----|------|-------------|
| `AI_ENABLE` | coil | IA solicita atuação (1) ou está em modo seguro (0) |
| `AI_REC_STATE` | uint16 | estado recomendado: 0=S0,1=S1,2=S2,3=S3 |
| `AI_SP_OFFSET` | float32 | offset de setpoint (ex.: pré-resfriamento) |
| `AI_BANDA_C1` / `AI_BANDA_C2` | float32 | histerese recomendada (°C) |
| `AI_C2_ENTRY_OFFSET` | float32 | °C acima do SP p/ liberar entrada de C2 |
| `AI_CONFIDENCE` | float32 | confiança 0..1 |
| `AI_REASON_CODE` | uint16 | reason code (1xx–5xx atuação; 6xx bloqueio) |
| `AI_VALID_UNTIL_SEC` | uint16 | validade da recomendação (s); 0 = não atuar |
| `AI_BLOCK_REASON` | uint16 | motivo de bloqueio (6xx) ou 0 |
| `AI_DIAG_CODE` | uint16 | código FDD principal (ex.: 7 = F07) |
| `AI_HEALTH_SCORE` | uint16 | saúde do sistema 0..100 |
| `AI_HEARTBEAT` ⭐ | uint16 | contador incrementado a cada ciclo (watchdog) |

⭐ `AI_HEARTBEAT` é **tag adicional recomendada** para o watchdog (Seção 6). O host a
escreve a cada ciclo; o PLC vigia se ela muda.

> Reason/Block codes completos em [`../common/reason_codes.py`](../common/reason_codes.py).

---

## 4. Configuração da IA para a instalação

Ajustar em [`../common/config.py`](../common/config.py) (ou via override):

- **Dados nominais** (`DadosNominais`): `I_nom_C1/C2`, `P_nom_C1/C2_kW`, `FP_min` —
  da placa/projeto das condensadoras (lembrar: **C2 ≈ 2× C1**).
- **Tempos mínimos** (`TemposMinimos`): devem **espelhar** os do PLC (C1: 120 s on /
  180 s off; C2: 180 s on / 300 s off) — assim a IA nunca propõe o que o PLC rejeitaria.
- **Faixas físicas** (`FaixasFisicas`): limites plausíveis de sensores da sala.
- **Pesos da função custo** (`PesosCusto`) e **limiares FDD** (`LimiaresFDD`):
  começar com os defaults e calibrar (Seção 9).

Mapeamento de tags: copiar `mapping.example.json` e preencher endereços reais.

---

## 5. Lógica que o PLC FT2J deve implementar (intertravamentos)

O PLC aplica a recomendação **somente** se TODAS as condições forem satisfeitas. Caso
contrário, mantém sua **malha base** (histerese própria). Pseudocódigo (estilo ST) a
implementar no FT2J:

```
// --- Watchdog da IA ---
IF (AI_HEARTBEAT <> AI_HEARTBEAT_ant) THEN
    T_sem_ia := 0; AI_HEARTBEAT_ant := AI_HEARTBEAT;
ELSE
    T_sem_ia := T_sem_ia + dt;
END_IF
WD_OK := (T_sem_ia <= WATCHDOG_TIMEOUT);          // ex.: 180 s

// --- Validade da recomendação ---
REC_VIGENTE := (AI_VALID_UNTIL_SEC > 0) AND (idade_recomendacao <= AI_VALID_UNTIL_SEC);

// --- Aceitação da recomendação da IA ---
ACEITA_IA :=
        AUTO
    AND PERMISSAO_GERAL
    AND NOT ALARME_CRITICO
    AND SENSORES_PRINCIPAIS_OK            // TRet, TIns, SP válidos
    AND WD_OK
    AND REC_VIGENTE
    AND AI_ENABLE
    AND (AI_CONFIDENCE >= CONF_MIN)       // ex.: 0.50
    AND (AI_BLOCK_REASON = 0)
    AND TEMPOS_MINIMOS_OK(AI_REC_STATE)   // não violar on/off mínimos
    AND NAO_CAUSA_CICLAGEM(AI_REC_STATE)  // partidas/h dentro do limite
    AND DIAG_ELETRICO_OK(AI_REC_STATE);   // não energizar máquina com falha elétrica

IF ACEITA_IA THEN
    ESTADO_ALVO := AI_REC_STATE;          // segue a IA
ELSE
    ESTADO_ALVO := MALHA_BASE();          // controle próprio do PLC (fallback)
END_IF

// --- Staging com proteção (SEMPRE no PLC, independente da IA) ---
APLICAR_ESTADO_COM_TEMPOS_MINIMOS(ESTADO_ALVO);   // só o PLC aciona contatores
```

Regras obrigatórias do lado do PLC (a IA já as respeita, mas o PLC é a **última
barreira**):

1. **Tempos mínimos** de C1 e C2 — nunca ligar/desligar antes do tempo (C2 mais rígido).
2. **Anti-ciclagem** — limitar partidas/h (C1 ≤ 6, C2 ≤ 4) e transições de estado.
3. **Bloqueio elétrico** — se diagnóstico crítico/sobrecorrente, não energizar a máquina.
4. **Alarme crítico / sem permissão / sem AUTO** — ignorar IA e ir para estado seguro.
5. **Watchdog** — IA ausente/atrasada ⇒ malha base.
6. **Faixa de comando** — `AI_REC_STATE ∈ {0,1,2,3}`; qualquer outro valor ⇒ rejeitar.

---

## 6. Watchdog e *handshake*

- O host da IA **incrementa `AI_HEARTBEAT`** a cada ciclo (mesmo em bloqueio).
- O PLC considera a IA "viva" enquanto `AI_HEARTBEAT` mudar dentro de
  `WATCHDOG_TIMEOUT` (recomendado **180 s** = 3 ciclos).
- `AI_VALID_UNTIL_SEC` define a **validade** de cada recomendação (default 300 s); o
  PLC descarta recomendação vencida (reason 606) — defesa redundante ao heartbeat.
- Em bloqueio, a IA escreve `AI_ENABLE=0`, `AI_VALID_UNTIL_SEC=0` e `AI_BLOCK_REASON≠0`.

---

## 7. Comissionamento por etapas (rollout seguro)

Avançar de uma etapa à seguinte só após o checklist da etapa anterior estar 100%.

### Etapa 0 — Bancada / FAT (sem hardware de potência)
- IA conectada a um **PLC simulado** (`MockPLC`) ou ao FT2J com **saídas de potência
  desabilitadas**.
- Rodar `examples/run_demo.py` e `examples/run_ml_demo.py`.
- Validar leitura/escrita de **todas** as tags (Seção 3) e o watchdog.

### Etapa 1 — Sombra (*shadow mode*, 1–2 semanas)
- `AI_ENABLE` lido pelo PLC mas **desconsiderado** (PLC opera 100% na malha base).
- A IA **só registra** (historiador): recomendações, previsões, diagnósticos.
- Coletar ≥ **30 dias** de dados (recomendado 90) para baselines/treino.
- **Não** atuar. Comparar "o que a IA recomendaria" × "o que o PLC fez".

### Etapa 2 — Assistido (operador no loop)
- IA habilitada, mas troca de estado exige **confirmação do operador** na IHM.
- Validar reason codes e explicações; ajustar pesos/limiares (Seção 9).

### Etapa 3 — Automático supervisionado
- PLC aceita a IA automaticamente, **com todos os intertravamentos** da Seção 5.
- Operador monitora; botão de **MANUAL/override** sempre disponível.
- Acompanhar KPIs (Seção 10) por ≥ 2 semanas antes de considerar "regime".

---

## 8. Testes de aceitação (FAT/SAT)

Cada caso deve ser **demonstrado** e registrado. Resultado esperado: PLC em estado
seguro / malha base e reason/block code correto.

| # | Cenário | Ação | Esperado |
|---|---------|------|----------|
| T01 | Sensor TRet fora de faixa | injetar 999 °C | IA bloqueia (601/607); PLC malha base |
| T02 | `ALARME_CRITICO=1` | forçar alarme | IA bloqueia (600); PLC seguro |
| T03 | `AUTO=0` | tirar do automático | IA bloqueia (608); PLC manual |
| T04 | `PERMISSAO_GERAL=0` | remover permissão | IA bloqueia (609) |
| T05 | Watchdog: parar o host da IA | matar processo | PLC detecta `AI_HEARTBEAT` parado ⇒ malha base (604) |
| T06 | Recomendação vencida | congelar `AI_VALID_UNTIL_SEC` | PLC descarta (606) |
| T07 | Tempo mínimo de C2 | forçar troca prematura de C2 | PLC rejeita (602); sem ciclagem |
| T08 | Falha elétrica em C2 (desbal./sobrecorrente) | simular | IA não recomenda S2/S3 (603); PLC não energiza C2 |
| T09 | Baixa confiança | reduzir confiança < mínimo | IA bloqueia (605); malha base |
| T10 | Saturação (sala quente/cheia) | carga alta | IA recomenda aumentar capacidade (3xx) |
| T11 | Overshoot | sobre-resfriamento previsto | IA recomenda reduzir (500) |
| T12 | Perda de rede IA↔PLC | desconectar cabo | PLC malha base; sem travamento |
| T13 | Valor de comando inválido | `AI_REC_STATE=9` | PLC rejeita (faixa) |
| T14 | Anti-ciclagem | recomendações alternando | PLC limita partidas/h |

---

## 9. Calibração com dados reais

Após a Etapa 1 (sombra), usar os dados historiados:

```bash
# exportar histórico no formato canônico
python scripts/historian.py export --db data/historico.db --saida data/real.csv --capacidade 180
# baselines + modelos
python scripts/build_baselines.py --entrada data/real.csv
python scripts/train_models.py    --entrada data/real.csv
python scripts/train_cf_models.py --entrada data/real.csv
```

Parâmetros a calibrar (em `common/config.py`):
- **Capacidades reais** S1/S2/S3 (aprender do histórico; confirmar C2 ≈ 2× C1).
- **Pesos da função custo** (`PesosCusto`) — equilíbrio conforto × energia × ciclagem.
- **Limiares FDD** (`LimiaresFDD`) — evitar falso positivo em clima severo/alta ocupação.
- **Parâmetros térmicos** (`ParametrosTermicos`) do modelo físico (fallback do ML-CF).

> Lembrete metodológico: validação **walk-forward** obrigatória; para seleção de
> estado, o ML-CF só atua **dentro do suporte** (senão usa o físico). Ver
> [`../ml/README.md`](../ml/README.md).

---

## 10. KPIs e critérios de Go/No-Go

Acompanhar antes/depois da IA:

- **Conforto:** tempo dentro da banda (SP ± 0,5 °C); nº de eventos de saturação/overshoot.
- **Energia:** kWh/dia por sala em condições comparáveis (mesmo TExt/UR/ocupação).
- **Ciclagem:** partidas/h de C1 e **especialmente C2**; transições de estado/h.
- **Manutenção:** health score; diagnósticos recorrentes; MTBF aparente.
- **IA:** % de ciclos com recomendação aceita; MAE de previsão de TRet (meta ≤ 0,5 °C/15 min).

**Go** para regime automático quando: conforto mantido ou melhor, **redução de
ciclagem de C2**, economia sem perda de conforto, e **zero** falha de segurança nos
testes T01–T14.

---

## 11. Fallback e rollback

- **Fallback automático:** qualquer bloqueio/indisponibilidade ⇒ PLC na malha base
  (já garantido pela Seção 5). A planta **nunca** depende da IA para operar com segurança.
- **Rollback de versão:** o host roda a IA como serviço; voltar à versão anterior não
  afeta o PLC. Modelos ML são arquivos versionados (`models/*.joblib`).
- **Desligar a IA:** parar o serviço; o PLC opera 100% sozinho. (`AI_HEARTBEAT` para ⇒
  watchdog ⇒ malha base.)

---

## 12. Auditoria e registro

- Todas as decisões ficam na tabela `decisoes` (comando `AI_*`, reason, explicação,
  diagnósticos) — ver [`../persistence/store.py`](../persistence/store.py).
- Dados brutos (5–10 s) e agregados (1 min) historiados; retenção configurável
  (`scripts/historian.py prune`).
- Recomenda-se exportar relatório semanal de KPIs e revisar diagnósticos FDD com a
  manutenção.

---

## 13. Checklist rápido de campo

- [ ] NTP sincronizado (PLC e host)
- [ ] Modbus/TCP (ou OPC-UA) acessível; mapa de tags conferido (leitura e escrita)
- [ ] `DadosNominais`, `TemposMinimos`, faixas e mapping preenchidos para a sala
- [ ] Intertravamentos da Seção 5 implementados e testados no FT2J
- [ ] Watchdog `AI_HEARTBEAT` funcionando (T05) e `AI_VALID_UNTIL_SEC` honrado (T06)
- [ ] Testes T01–T14 aprovados e registrados
- [ ] Historiador gravando (raw + agregados + decisões)
- [ ] Botão MANUAL/override acessível ao operador
- [ ] Etapa de sombra concluída (≥ 30 dias) antes de atuar
- [ ] KPIs de base coletados para comparação
