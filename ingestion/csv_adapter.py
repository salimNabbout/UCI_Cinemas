"""
Adaptador CSV / historiador → DataFrame canônico.

ingest_csv(caminho_csv, mapping) executa:
  1. lê o CSV bruto;
  2. aplica o mapeamento (renomeia, converte unidades, interpreta booleanos);
  3. reamostra para 1 minuto;
  4. deriva colunas (estado, DeltaT, P_total, taxas, ciclagem, fase, tempo…);
  5. valida faixas e retorna (DataFrame canônico, relatório).

O DataFrame de saída é idêntico em formato ao do gerador sintético, podendo ir
direto para `ml/build_baselines` e `ml/train`/`train_cf`.
"""

from __future__ import annotations

from typing import Tuple

import pandas as pd

from ingestion import schema
from ingestion.mapping import aplicar_mapping_df, carregar_mapping


def ingest_df(df_raw: pd.DataFrame, mapping: dict) -> Tuple[pd.DataFrame, dict]:
    canonico_parcial = aplicar_mapping_df(df_raw, mapping)
    canonico_parcial = schema.garantir_datetime(
        canonico_parcial, mapping.get("timestamp", {}).get("formato"))
    reamostrado = schema.resample_1min(canonico_parcial)
    derivado = schema.derivar(
        reamostrado,
        capacidade_sala=int(mapping.get("capacidade_sala", 0)),
        sala_id=mapping.get("sala_id", "SALA"))
    relatorio = schema.validar(derivado)
    return derivado, relatorio


def ingest_csv(caminho_csv: str, caminho_mapping: str) -> Tuple[pd.DataFrame, dict]:
    mapping = carregar_mapping(caminho_mapping)
    df_raw = pd.read_csv(caminho_csv)
    return ingest_df(df_raw, mapping)
