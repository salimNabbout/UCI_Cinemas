"""
Ingestão de dados reais → formato canônico do pipeline.

- `schema`: colunas canônicas, derivação e validação.
- `mapping`: mapeia tags do sistema real → nomes canônicos (+ unidades/booleanos).
- `csv_adapter`: CSV/historiador → DataFrame canônico (treino/baselines).
- `plc_modbus` / `plc_opcua`: leitura AO VIVO → `LeituraBruta` (PLCInterface).
"""
