"""Testes da camada de ingestão (mapeamento, CSV→canônico, conversões ao vivo)."""

import struct
from datetime import datetime, timedelta

import pandas as pd
import pytest

from ingestion.csv_adapter import ingest_df
from ingestion.mapping import aplicar_mapping_df, dict_para_leitura
from ingestion.plc_modbus import _decodar, montar_leitura_de_tags
from ingestion.schema import CANONICAS, validar
from ml.baselines import construir_baselines
from ml.dataset import montar_supervisionado

MAPPING = {
    "sala_id": "SALA_03", "capacidade_sala": 180,
    "timestamp": {"coluna": "datahora", "formato": "%Y-%m-%d %H:%M:%S"},
    "colunas": {
        "TRet": "temp_retorno", "TIns": "temp_insuflamento", "TExt": "temp_externa",
        "UR": "umidade", "SP": "setpoint", "C1_ON": "cond1_status",
        "C2_ON": "cond2_status", "P_C1": "pot_c1_w", "P_C2": "pot_c2_w",
        "N_pessoas": "publico", "AUTO": "modo_auto", "PERMISSAO_GERAL": "permissao",
        "ALARME_CRITICO": "alarme",
    },
    "unidades": {"P_C1": {"escala": 0.001}, "P_C2": {"escala": 0.001}},
    "booleanos": {"verdadeiro": [1, "1", "true", "ON"]},
}


def _raw(n_min=120):
    base = datetime(2026, 1, 5, 13, 0, 0)
    linhas = []
    for i in range(n_min):
        c1 = 1 if i >= 30 else 0           # liga C1 no minuto 30 (gera partida)
        n = 0 if i < 20 else (90 if i < 100 else 10)
        tret = 26.0 - 0.005 * i
        linhas.append({
            "datahora": (base + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"),
            "temp_retorno": tret, "temp_insuflamento": tret - (8.0 if c1 else 0.3),
            "temp_externa": 31.0, "umidade": 58.0, "setpoint": 24.0,
            "cond1_status": c1, "cond2_status": 0,
            "pot_c1_w": 7000 if c1 else 0, "pot_c2_w": 0,
            "publico": n, "modo_auto": 1, "permissao": 1, "alarme": 0,
        })
    return pd.DataFrame(linhas)


def test_aplicar_mapping_renomeia_e_converte():
    out = aplicar_mapping_df(_raw(3), MAPPING)
    assert "TRet" in out.columns and "temp_retorno" not in out.columns
    assert out["C1_ON"].dtype == bool
    # W -> kW
    out2 = aplicar_mapping_df(_raw(40), MAPPING)
    ligados = out2[out2["C1_ON"]]
    assert abs(ligados["P_C1"].iloc[0] - 7.0) < 1e-6


def test_ingest_df_deriva_canonicas():
    df, rel = ingest_df(_raw(120), MAPPING)
    assert set(df.columns) <= set(CANONICAS)
    # estado derivado de C1/C2
    assert (df.loc[df["estado"] == "S1", "C1_ON"]).all()
    assert (df["estado"].isin(["S0", "S1", "S2", "S3"])).all()
    # DeltaT e P_total coerentes onde C1 ligado
    s1 = df[df["estado"] == "S1"]
    assert (s1["DeltaT"] > 5).all()
    assert (s1["P_total"] > 6).all()
    # taxa de ocupacao = N/cap
    assert df["taxa_ocupacao"].max() <= 1.0
    # houve ao menos uma partida de C1 registrada
    assert df["partidas_C1_h"].max() >= 1
    assert rel["ok"] is True


def test_validar_detecta_fora_de_faixa():
    raw = _raw(5)
    raw.loc[0, "temp_retorno"] = 999.0     # fora de faixa
    df, rel = ingest_df(raw, MAPPING)
    assert rel["fora_de_faixa"].get("TRet", 0) >= 1
    assert rel["ok"] is False


def test_compativel_com_pipeline():
    df, _ = ingest_df(_raw(120), MAPPING)
    sup = montar_supervisionado(df)
    assert len(sup) > 0                      # alvos multi-horizonte gerados
    bl = construir_baselines(df)
    assert len(bl.segmentos) >= 1


def test_dict_para_leitura_ao_vivo():
    tags = {"temp_retorno": 26.5, "pot_c1_w": 7000, "cond1_status": 1,
            "cond2_status": 0, "modo_auto": 1, "setpoint": 24.0}
    leit = dict_para_leitura(tags, MAPPING, "2026-01-05 21:30:00")
    assert leit.TRet == 26.5
    assert abs(leit.P_C1 - 7.0) < 1e-6       # W->kW
    assert leit.C1_ON is True and leit.C2_ON is False
    assert leit.AUTO is True


def test_modbus_decodar():
    assert _decodar("coil", [True]) is True
    assert _decodar("uint16", [5]) == 5
    assert _decodar("int16", [0xFFFF]) == -1
    hi, lo = struct.unpack(">HH", struct.pack(">f", 24.5))
    assert abs(_decodar("float32", [hi, lo]) - 24.5) < 1e-4


def test_montar_leitura_de_tags():
    tags = {"temp_retorno": 25.0, "cond1_status": 1, "cond2_status": 1,
            "setpoint": 24.0, "modo_auto": 1}
    leit = montar_leitura_de_tags(tags, MAPPING, "2026-01-05 21:30:00")
    assert leit.TRet == 25.0 and leit.C1_ON and leit.C2_ON
