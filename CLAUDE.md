# CLAUDE.md — Onboarding do repositório `hvac-agentic`

Guia de trabalho para agentes/desenvolvedores. Alta densidade: aponta para os docs
longos em vez de repeti-los. Leia também: [`README.md`](README.md),
[`ARQUITETURA.md`](ARQUITETURA.md), [`ml/README.md`](ml/README.md),
[`ingestion/README.md`](ingestion/README.md),
[`docs/comissionamento_ft2j.md`](docs/comissionamento_ft2j.md).

## O que é

IA **supervisória** (Orquestrador + 6 Skills) para otimização térmica/energética e
manutenção preditiva do HVAC de salas de cinema, sobre o PLC **IDEC FT2J**. Sistema
físico: 1 evaporadora, 2 condensadoras liga/desliga — **C1** menor, **C2 ≈ 2× C1**.
Estados S0/S1/S2/S3 = nenhuma / C1 / C2 / ambas.

## ⛔ Invariante de segurança (NUNCA violar)

> **A IA só recomenda; o PLC decide e aciona.** Nenhum código deve comandar saídas
> físicas. A IA escreve apenas tags `AI_*` (recomendação supervisória). Em qualquer
> dúvida → **modo seguro / bloqueio**.

Regras de design decorrentes:
- **Nenhuma Skill isolada** emite a saída final — só o **Orquestrador**.
- **Defesa em profundidade:** a Skill 06 aplica bloqueios e o Orquestrador
  **revalida e endurece** (`_validar_e_endurecer`) antes de emitir.
- Toda saída tem **reason code** (`common/reason_codes.py`) e validade
  (`AI_VALID_UNTIL_SEC`); o Orquestrador incrementa `AI_HEARTBEAT` a cada ciclo (watchdog).
- A camada IA **espelha** os intertravamentos do PLC (tempos mínimos, anti-ciclagem)
  para nunca propor o que o PLC rejeitaria — mas o **PLC é a autoridade final**.

## Mapa do código

| Pasta | Papel | Pontos de entrada |
|-------|-------|-------------------|
| `common/` | contratos Pydantic, config, reason codes, histórico | `schemas.py`, `config.py`, `reason_codes.py`, `history.py`, `skill_base.py` |
| `orchestrator/` | ciclo 60 s, gates, endurecimento, auditoria, I/O PLC | `orchestrator.py`, `plc_interface.py` |
| `skills/skill01..06/` | 6 Skills (responsabilidade única) | cada uma com `skill.py` |
| `ml/` | sintético → baselines → treino (walk-forward) + contrafactual | `synthetic.py`, `dataset.py`, `baselines.py`, `train.py`, `train_cf.py`, `predictor.py` |
| `ingestion/` | dados reais → canônico (CSV) e ao vivo (Modbus/OPC-UA) | `schema.py`, `mapping.py`, `csv_adapter.py`, `plc_modbus.py`, `plc_opcua.py` |
| `persistence/` | historiador SQLite (raw 5–10s, agregados 1min, decisões) | `store.py` |
| `dashboard/` | auditoria em HTML/SVG offline | `report.py`, `svg.py` |
| `presentation/` | deck de apresentação HTML offline | `deck.py` |
| `scripts/` | CLIs | `gen_synthetic`, `build_baselines`, `train_models`, `train_cf_models`, `ingest_csv`, `historian`, `dashboard`, `present` |
| `examples/` | demos | `run_demo.py`, `run_ml_demo.py` |
| `docs/` | comissionamento FT2J, resumo executivo | — |

Fluxo do ciclo: `LeituraBruta → Skill01 → Skill02 → Skill03 → Skill04 → Skill05 →
Skill06 → SaidaFinal` (ver `orchestrator/orchestrator.py::executar_ciclo`).

## Convenções

- **Contratos primeiro:** toda fronteira entre componentes é um modelo Pydantic em
  `common/schemas.py`. Entradas/saídas validadas automaticamente.
- **Nomes fiéis ao spec:** mistura PT/EN proposital (`TRet`, `Erro_SP`, `estado_recomendado`).
  Comentários e docstrings em **pt-BR**.
- **Padrão de referência de Skill** (replicar ao criar/editar): `SKILL.md`,
  `references/{input_schema,output_schema,domain_rules}.md`,
  `scripts/validate_output.py`, `agents/agent.yaml`, implementação + testes.
- **Fonte única de verdade da topologia:** `common/config.py::ESTADO_PARA_RELES` /
  `RELES_PARA_ESTADO` (estado ↔ (C1_ON, C2_ON)).
- **Todos os parâmetros calibráveis** vivem em `common/config.py` (dataclasses
  `FaixasFisicas`, `TemposMinimos`, `PesosCusto`, `LimiaresFDD`, `ParametrosTermicos`,
  `BandasControle`, `DadosNominais`). **Não** espalhar números mágicos pelo código.

## Como rodar

```bash
python -m pip install -e .[dev]      # pydantic + pytest  (ML/ingestão: .[ml])
pytest -q                            # 74 testes (~40s; o ML treina modelos reais)
python examples/run_demo.py          # ciclo completo, 3 cenários
python examples/run_ml_demo.py       # físico vs ML-global vs ML-CF (requer treino antes)
```

Pipeline de ML / dados / artefatos:
```bash
python scripts/gen_synthetic.py --dias 30 --degradar 0.2
python scripts/build_baselines.py
python scripts/train_models.py        # global
python scripts/train_cf_models.py     # contrafactual por estado
python scripts/historian.py report --db data/historico.db
python scripts/dashboard.py --db data/historico.db --saida data/dashboard.html
python scripts/present.py --saida data/apresentacao.html
```

## Ambiente

- **Windows**, **Python 3.14**, **Pydantic 2.x** (obrigatório). Extras opcionais já
  instalados: numpy/pandas/scikit-learn/joblib. **LightGBM não é usado** — o treino usa
  `HistGradientBoostingRegressor` (scikit-learn).
- Artefatos gerados (`data/*.csv|*.db|*.html`, `models/*`) são **git-ignored**.

## ⚠️ Armadilhas conhecidas (aprendidas no caminho)

1. **Console Windows cp1252:** `print()` quebra com não-ASCII (`←`, `→`, `°`). Use ASCII
   em mensagens de CLI. Ao **gravar arquivos**, sempre `encoding="utf-8"`.
2. **HTML/SVG offline:** dashboard e deck **não** podem usar CDN/JS externo (rede do
   cinema é isolada). SVG é gerado em Python puro; o teste do deck checa ausência de
   `http(s)://`.
3. **ML contrafactual (essencial):** o modelo **global** não diferencia estados (o
   controlador mantém TRet ~ SP → confusão). Use os **modelos por estado**
   (`train_cf` / `CFPreditor`), treinados só em **janelas de estado constante** com
   **features exógenas**. Há **guarda de suporte**: fora do domínio observado → **fallback
   físico RC**. Para seleção de estado, o físico é o mais confiável; o ML-CF agrega
   precisão dentro do suporte. Detalhes/ressalvas: `ml/README.md`.
4. **Sem vazamento temporal:** validação é **walk-forward** (treina no passado, testa no
   futuro). Nunca usar split aleatório nem features de futuro.
5. **Determinismo:** `ml/synthetic.gerar(seed=...)` é determinístico. Testes de ML
   treinam de verdade → suíte leva ~40 s (normal).
6. **Persistência:** `INSERT` no SQLite exige nº de `?` = nº de colunas (bug já corrigido
   uma vez em `agregados_1min`). Conferir ao alterar schema.

## Ao alterar/estender

- **Novo parâmetro de tuning** → `common/config.py` (dataclass apropriada), não inline.
- **Mudou um contrato** (`common/schemas.py`) → atualize o `validate_output.py` da Skill,
  o `references/*.md` e os testes.
- **Nova Skill / nova regra FDD / novo reason code** → siga o padrão de referência e
  registre o código em `common/reason_codes.py`.
- **Nova fonte de dados** → adicione mapeamento em `ingestion/config/*.json`; a derivação
  canônica (`ingestion/schema.py::derivar`) é a fonte única — reuse-a (o historiador já faz).
- **Sempre rode `pytest -q`** antes de concluir. Acrescente teste para todo comportamento novo.

## Estado atual

Roadmap 1–12 concluído (ver `README.md`). Pendente apenas o que **depende da instalação**:
conectar dados reais, calibrar (`config.py`) e rodar a etapa de **sombra** (≥30 dias,
sem atuar) — ver `docs/comissionamento_ft2j.md`.
