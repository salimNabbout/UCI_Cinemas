# HVAC Agentic — Otimização térmica/energética e manutenção preditiva (salas de cinema)

Arquitetura de IA **agentica baseada em Skills**, coordenada por um **Agente Orquestrador**, para
otimização térmica, energética e manutenção preditiva de um sistema HVAC de salas de cinema.

A IA é uma **camada supervisória, preditiva, diagnóstica e otimizadora**. O **PLC IDEC FT2J**
permanece responsável por segurança, intertravamentos, tempos mínimos, permissões, bloqueios e
comando final das saídas físicas. **A IA nunca comanda diretamente bobinas/contatores/saídas.**

## Sistema físico

- 1 evaporadora, 2 condensadoras (liga/desliga).
- **C1** = menor capacidade. **C2** ≈ 2× a capacidade da C1 (nunca tratá-las como equivalentes).

| Estado | C1 | C2 | Capacidade relativa inicial |
|--------|----|----|------------------------------|
| S0     | off| off| 0 |
| S1     | on | off| 1 |
| S2     | off| on | 2 |
| S3     | on | on | 3 |

> As capacidades são aproximações iniciais; o sistema deve **aprender os valores reais** do histórico.

## Componentes

| Componente | Pasta | Status |
|------------|-------|--------|
| Agente Orquestrador | `orchestrator/` | ✅ Implementado |
| Skill 01 — Aquisição e Contexto | `skills/skill01_data_context/` | ✅ Implementado |
| Skill 02 — Ocupação / População | `skills/skill02_occupancy/` | ✅ Implementado (modelo híbrido) |
| Skill 03 — Predição Térmica-Energética | `skills/skill03_prediction/` | ✅ Implementado (RC calibrável; hook ML) |
| Skill 04 — FDD / Diagnóstico / Manutenção | `skills/skill04_fdd/` | ✅ Implementado (F01–F20 + inferência) |
| Skill 05 — Otimização de Controle | `skills/skill05_optimization/` | ✅ Implementado (função custo + 10 regras) |
| Skill 06 — Supervisão Final e Explicação | `skills/skill06_supervisor/` | ✅ Implementado (modo seguro + explicação) |

Cada Skill segue o padrão de referência: `SKILL.md`, `references/` (input/output/domain),
`scripts/validate_output.py`, `agents/agent.yaml` e implementação + testes. **43 testes** cobrem
Skills e Orquestrador; **6 validadores** garantem os contratos. Falta calibrar parâmetros com dados
reais e treinar os modelos de ML (Skill 03) — ver Roadmap.

## Princípio de segurança

A IA escreve **apenas recomendações supervisórias** (`AI_ENABLE`, `AI_REC_STATE`, `AI_SP_OFFSET`,
`AI_CONFIDENCE`, `AI_REASON_CODE`, `AI_VALID_UNTIL_SEC`, `AI_BLOCK_REASON`, …). O PLC decide
aceitar ou rejeitar. Em qualquer dúvida — sensor inválido, baixa confiança, tempo mínimo,
diagnóstico elétrico crítico, watchdog expirado — a recomendação é **bloqueada** (modo seguro).

## Como rodar

```bash
cd hvac-agentic
python -m pip install -e .[dev]        # pydantic + pytest
python examples/run_demo.py            # ciclo completo do Orquestrador (3 cenários)
pytest -q                              # 49 testes (Skills, Orquestrador, ML)
```

### Pipeline de ML (dados sintéticos → baselines → treino walk-forward)

```bash
python -m pip install -e .[ml]                          # numpy/pandas/scikit-learn/joblib
python scripts/gen_synthetic.py --dias 30 --degradar 0.2
python scripts/build_baselines.py
python scripts/train_models.py                          # modelo global + métricas walk-forward
python scripts/train_cf_models.py                       # modelos contrafactuais por estado
python examples/run_ml_demo.py                          # físico vs ML-global vs ML-CF no Orquestrador
```

Detalhes e ressalvas metodológicas: [`ml/README.md`](ml/README.md).

## Estrutura

```
hvac-agentic/
├── CLAUDE.md                 # onboarding do repo (convenções, invariantes, armadilhas)
├── ARQUITETURA.md            # documento mestre da arquitetura (referência viva)
├── common/                   # contratos, config e reason codes compartilhados
│   ├── schemas.py            # modelos Pydantic (contratos entre Skills)
│   ├── config.py             # faixas, tempos mínimos, pesos, capacidades, limiares FDD
│   └── reason_codes.py       # reason codes padronizados (100..606)
├── orchestrator/
│   ├── orchestrator.py       # ciclo de 60 s, encadeamento, validação, modo seguro
│   ├── plc_interface.py      # interface PLC (abstrata) + mock em memória
│   └── SKILL.md
├── skills/
│   └── skill01_data_context/ # PADRÃO DE REFERÊNCIA completo
│       ├── SKILL.md
│       ├── agents/agent.yaml
│       ├── references/{input_schema,output_schema,domain_rules}.md
│       ├── scripts/validate_output.py
│       ├── schemas.py
│       └── skill.py
├── ml/                       # pipeline de ML (sintético → baselines → treino + contrafactual)
│   ├── synthetic.py · dataset.py · baselines.py · train.py · train_cf.py · predictor.py
│   └── README.md
├── ingestion/                # dados reais → canônico (CSV) e ao vivo (Modbus/OPC-UA)
│   ├── schema.py · mapping.py · csv_adapter.py · plc_modbus.py · plc_opcua.py
│   └── config/mapping.example.json · README.md
├── persistence/              # historiador SQLite (raw 5-10s · agregados 1min · decisões)
│   └── store.py
├── dashboard/                # auditoria: HTML autocontido com gráficos SVG (offline)
│   ├── report.py · svg.py
├── presentation/             # deck de apresentação HTML (offline, navegável, PDF)
│   └── deck.py
├── docs/                     # comissionamento_ft2j.md (campo) · resumo_executivo.md (gestão)
├── scripts/                  # CLIs: gen_synthetic · build/train · ingest_csv · historian · dashboard · present
├── examples/                 # run_demo.py · run_ml_demo.py
└── tests/                    # 74 testes
```

## Roadmap de iterações

1. Orquestrador + Skill 01 como referência; Skills 02–06 como stubs seguros. ✅
2. Skill 04 (FDD completa: F01–F20 + inferência). ✅
3. Skill 02 (ocupação: modelo híbrido). ✅
4. Skill 03 (predição multi-horizonte RC + hook de ML). ✅
5. Skill 05/06 (função custo + 10 regras + bandas; supervisão/modo seguro). ✅
6. Pipeline de ML com **dados sintéticos**: gerador, baselines, treino walk-forward,
   preditor acoplável à Skill 03. ✅
7. **Modelos contrafactuais por estado** (um por estado, janelas de estado constante)
   + guarda de suporte com fallback físico. ✅
8. Camada de **ingestão de dados reais** (CSV + Modbus/OPC-UA → canônico/`LeituraBruta`). ✅
9. **Persistência/historização** (SQLite: raw 5-10s, agregados 1min, decisões auditáveis,
   janela p/ FDD, export canônico p/ ML, retenção). ✅
10. **Guia de comissionamento do FT2J** (intertravamentos no PLC, watchdog/heartbeat,
    rollout em etapas, testes de aceitação T01–T14): [`docs/comissionamento_ft2j.md`](docs/comissionamento_ft2j.md). ✅
11. **Dashboard de auditoria** (HTML autocontido, gráficos SVG offline): KPIs de
    conforto/energia/ciclagem, reason codes, estados, diagnósticos e últimas decisões.
    `python scripts/dashboard.py --db data/historico.db --saida data/dashboard.html`. ✅
12. **Resumo executivo** (`docs/resumo_executivo.md`) + **deck de apresentação** HTML
    offline (`python scripts/present.py`). ✅
13. **(próxima)** Conectar dados reais da instalação; re-treinar/re-calibrar
    (capacidades, pesos, limiares) e operar em regime.
