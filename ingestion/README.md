# Ingestão de dados reais

Normaliza dados do sistema real para o **formato canônico** do pipeline — o mesmo do
gerador sintético (treino/baselines) e do `LeituraBruta` (operação ao vivo). Quando os
dados reais chegarem, basta editar **um arquivo de mapeamento** de tags.

## Dois caminhos

```
Histórico (CSV/historiador) ─► ingestion.csv_adapter ─► data/real.csv (canônico)
                                                         └► build_baselines / train / train_cf

Ao vivo (PLC FT2J/medidor) ─► ingestion.plc_modbus | plc_opcua ─► LeituraBruta ─► Orquestrador
```

## Mapeamento (um único JSON)

`ingestion/config/mapping.example.json`. Seções:
- `sala_id`, `capacidade_sala`, `timestamp` (coluna + formato);
- `colunas`: `canônico → tag/coluna de origem`;
- `unidades`: escala/offset por canônico (ex.: W→kW com `escala: 0.001`);
- `booleanos.verdadeiro`: valores tratados como `True` (C1_ON/C2_ON/AUTO/…);
- `modbus` + `registros`/`registros_escrita` (leitura ao vivo Modbus);
- `opcua` + `nodes`/`nodes_escrita` (leitura ao vivo OPC-UA).

## Histórico → CSV canônico

```bash
python scripts/ingest_csv.py --entrada bruto.csv \
    --mapping ingestion/config/mapping.example.json --saida data/real.csv
# depois:
python scripts/build_baselines.py --entrada data/real.csv
python scripts/train_models.py    --entrada data/real.csv
python scripts/train_cf_models.py --entrada data/real.csv
```

A ingestão: aplica o mapeamento → **reamostra para 1 min** → **deriva**
(estado, cap, DeltaT, Erro_SP, P_total, Indice_Efic, taxa_ocupação, fase, dia,
minuto_dia, dow, Taxa_TRet, partidas/h, transições/h) → **valida faixas** e emite um
relatório (faltantes, fora de faixa, colunas requeridas ausentes).

Colunas medidas mínimas: `timestamp, TRet, TIns, TExt, UR, SP, C1_ON, C2_ON`
(+ `P_C1/P_C2` ou `P_total` para energia; `N_pessoas` ou `taxa_ocupacao` para ocupação).

## Ao vivo (operação)

```python
from ingestion.mapping import carregar_mapping
from ingestion.plc_modbus import ModbusPLC          # ou OpcUaPLC
from orchestrator import Orquestrador
from ml.predictor import CFPreditor

mapping = carregar_mapping("ingestion/config/mapping.example.json")
plc = ModbusPLC(mapping)                              # implementa PLCInterface
orq = Orquestrador(plc=plc, preditor_ml=CFPreditor.carregar("models/predictor_cf.joblib"))

leitura = plc.ler()                                  # registradores → LeituraBruta
saida = orq.executar_ciclo(leitura)                  # decide
plc.escrever_recomendacao(saida.comando_supervisorio)  # grava só tags AI_*
```

`pymodbus`/`asyncua` são importados **sob demanda** (o módulo carrega sem eles). A
conversão tag→`LeituraBruta` (`dict_para_leitura`, `montar_leitura_de_tags`, `_decodar`)
é testável **offline**, sem hardware.

## Segurança

Os adaptadores **só escrevem as tags `AI_*`** (recomendação). Nunca acionam bobinas,
contatores ou saídas finais — isso é responsabilidade exclusiva do PLC FT2J.

## Ressalvas

- `fase` é inferida por heurística quando ausente; prefira fornecer a fase real ou a
  agenda de sessões (a Skill 02 também infere por horários).
- Endereços Modbus/nós OPC-UA no exemplo são ilustrativos — ajuste ao FT2J/medidor.
- `word_order` Modbus (big/little) varia por equipamento; confirme a ordem de palavras.
