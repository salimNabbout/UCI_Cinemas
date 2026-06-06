"""
Mapeamento de tags do sistema real → nomes canônicos.

Arquivo de mapeamento (JSON; YAML opcional se PyYAML estiver instalado) descreve:
  - sala_id, capacidade_sala
  - timestamp: {coluna, formato}
  - colunas: { canônico: tag_de_origem }
  - unidades: { canônico: {escala, offset} }   (ex.: W→kW escala=0.001)
  - booleanos: { verdadeiro: [...valores...] }  (para C1_ON/C2_ON)

A mesma config serve para CSV (DataFrame) e para leitura ao vivo (dict→LeituraBruta).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

import pandas as pd

from common.schemas import LeituraBruta

_TRUTHY_PADRAO = [1, "1", "true", "True", "TRUE", "on", "ON", "on", True, "ligado", "LIGADO"]


def carregar_mapping(caminho: str) -> dict:
    """Carrega JSON (ou YAML se disponível)."""
    p = Path(caminho)
    texto = p.read_text(encoding="utf-8")
    if p.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # opcional
            return yaml.safe_load(texto)
        except ImportError as e:
            raise RuntimeError("PyYAML não instalado; use mapping .json") from e
    return json.loads(texto)


def _truthy(mapping: dict):
    return set(map(str, mapping.get("booleanos", {}).get("verdadeiro", _TRUTHY_PADRAO)))


def _converter_unidade(valor, conv: dict):
    if valor is None:
        return None
    return valor * conv.get("escala", 1.0) + conv.get("offset", 0.0)


def aplicar_mapping_df(df_raw: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Renomeia colunas, converte unidades e interpreta booleanos (CSV → canônico parcial)."""
    colunas: Dict[str, str] = mapping.get("colunas", {})
    unidades: Dict[str, dict] = mapping.get("unidades", {})
    truthy = _truthy(mapping)

    out = pd.DataFrame()
    # timestamp
    ts_cfg = mapping.get("timestamp", {})
    ts_col = ts_cfg.get("coluna", "timestamp")
    if ts_col not in df_raw.columns:
        raise KeyError(f"coluna de timestamp '{ts_col}' ausente no CSV")
    out["timestamp"] = df_raw[ts_col]

    for canonico, origem in colunas.items():
        if origem not in df_raw.columns:
            continue  # opcional; ausências tratadas na derivação/validação
        serie = df_raw[origem]
        if canonico in ("C1_ON", "C2_ON"):
            out[canonico] = serie.astype(str).isin(truthy)
        else:
            serie = pd.to_numeric(serie, errors="coerce")
            if canonico in unidades:
                conv = unidades[canonico]
                serie = serie * conv.get("escala", 1.0) + conv.get("offset", 0.0)
            out[canonico] = serie
    return out


def dict_para_leitura(tags: Dict[str, object], mapping: dict,
                      timestamp: str, sala_id: str | None = None) -> LeituraBruta:
    """
    Converte um snapshot de tags do PLC/medidor (dict origem→valor) em LeituraBruta,
    para uso AO VIVO pelos adaptadores Modbus/OPC-UA.
    """
    colunas: Dict[str, str] = mapping.get("colunas", {})
    unidades: Dict[str, dict] = mapping.get("unidades", {})
    truthy = _truthy(mapping)
    kwargs: Dict[str, object] = {
        "timestamp": timestamp,
        "sala_id": sala_id or mapping.get("sala_id", "SALA"),
    }
    for canonico, origem in colunas.items():
        if origem not in tags:
            continue
        valor = tags[origem]
        if canonico in ("C1_ON", "C2_ON", "AUTO", "PERMISSAO_GERAL", "ALARME_CRITICO"):
            kwargs[canonico] = str(valor) in truthy
        else:
            try:
                v = float(valor)
            except (TypeError, ValueError):
                continue
            if canonico in unidades:
                v = _converter_unidade(v, unidades[canonico])
            kwargs[canonico] = v
    return LeituraBruta(**kwargs)
