"""
Esquema canônico de dados + derivação + validação.

O DataFrame canônico tem as MESMAS colunas que o gerador sintético produz e que o
pipeline (`ml/dataset.py`, `ml/baselines.py`) consome. Esta camada garante que dados
reais (de qualquer origem) cheguem nesse formato.

Fluxo típico: aplicar mapeamento → `resample_1min` → `derivar` → `validar`.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from common.config import CONFIG_PADRAO, RELES_PARA_ESTADO, CAPACIDADE_RELATIVA

# Colunas medidas mínimas que a origem precisa fornecer (após mapeamento).
REQUERIDAS_MEDIDAS = ["timestamp", "TRet", "TIns", "TExt", "UR", "SP", "C1_ON", "C2_ON"]

# Conjunto canônico completo (medidas + derivadas) usado pelo pipeline.
CANONICAS: List[str] = [
    "timestamp", "dia", "minuto_dia", "dow",
    "TRet", "TIns", "TExt", "UR", "SP", "DeltaT", "Erro_SP", "Taxa_TRet",
    "C1_ON", "C2_ON", "estado", "cap",
    "N_pessoas", "taxa_ocupacao", "fase",
    "P_C1", "P_C2", "P_total", "Indice_Efic",
    "partidas_C1_h", "partidas_C2_h", "transicoes_h",
]

DOW_NOME = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]


def garantir_datetime(df: pd.DataFrame, formato: Optional[str] = None) -> pd.DataFrame:
    out = df.copy()
    out["_dt"] = pd.to_datetime(out["timestamp"], format=formato, errors="coerce")
    n_invalidos = int(out["_dt"].isna().sum())
    if n_invalidos:
        out = out.dropna(subset=["_dt"]).reset_index(drop=True)
    return out.sort_values("_dt").reset_index(drop=True)


def resample_1min(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega para 1 minuto. Numéricos → média; booleanos → maioria; texto → último."""
    if "_dt" not in df.columns:
        df = garantir_datetime(df)
    g = df.set_index("_dt")
    num_cols = g.select_dtypes(include="number").columns.tolist()
    bool_cols = [c for c in ("C1_ON", "C2_ON") if c in g.columns]
    agg: Dict[str, str] = {c: "mean" for c in num_cols if c not in bool_cols}
    for c in bool_cols:
        agg[c] = "mean"  # fração ligada no minuto
    res = g.resample("1min").agg(agg)
    res = res.dropna(how="all").reset_index()
    for c in bool_cols:
        res[c] = res[c] >= 0.5
    res["timestamp"] = res["_dt"].dt.strftime("%Y-%m-%d %H:%M:%S")
    return res


def _contagens_rolantes(estado: pd.Series, dt: pd.Series) -> Dict[str, list]:
    """partidas_C1_h, partidas_C2_h, transicoes_h via janela de 60 min."""
    estados = estado.tolist()
    tempos = dt.tolist()
    p1, p2, tr = [], [], []
    ev1, ev2, evt = [], [], []
    prev = None
    for i, e in enumerate(estados):
        t = tempos[i]
        if prev is not None and e != prev:
            evt.append(t)
            c1p, c2p = RELES_PARA_ESTADO_INV(prev)
            c1n, c2n = RELES_PARA_ESTADO_INV(e)
            if not c1p and c1n:
                ev1.append(t)
            if not c2p and c2n:
                ev2.append(t)
        prev = e
        corte = t - pd.Timedelta(minutes=60)
        ev1 = [x for x in ev1 if x > corte]
        ev2 = [x for x in ev2 if x > corte]
        evt = [x for x in evt if x > corte]
        p1.append(len(ev1))
        p2.append(len(ev2))
        tr.append(len(evt))
    return {"partidas_C1_h": p1, "partidas_C2_h": p2, "transicoes_h": tr}


def RELES_PARA_ESTADO_INV(estado: str):
    """Estado (S0..S3) -> (C1_ON, C2_ON)."""
    from common.config import ESTADO_PARA_RELES
    return ESTADO_PARA_RELES[estado]


def _fase_heuristica(taxa: pd.Series) -> List[str]:
    """Fase aproximada a partir da ocupação e sua tendência (5 min)."""
    tend = taxa.diff(5).fillna(0.0)
    out = []
    for v, d in zip(taxa.tolist(), tend.tolist()):
        if v < 0.02:
            out.append("sala_vazia")
        elif d > 0.03:
            out.append("entrada_publico")
        elif d < -0.03:
            out.append("saida_publico")
        else:
            out.append("sessao_em_andamento")
    return out


def derivar(df: pd.DataFrame, capacidade_sala: int,
            sala_id: str = "SALA") -> pd.DataFrame:
    """Calcula todas as colunas derivadas a partir das medidas canônicas."""
    out = df.copy()
    if "_dt" not in out.columns:
        out = garantir_datetime(out)

    # estado / cap
    out["estado"] = [RELES_PARA_ESTADO[(bool(a), bool(b))]
                     for a, b in zip(out["C1_ON"], out["C2_ON"])]
    out["cap"] = out["estado"].map(CAPACIDADE_RELATIVA).astype(float)

    # térmicas
    if "DeltaT" not in out or out["DeltaT"].isna().all():
        out["DeltaT"] = out["TRet"] - out["TIns"]
    out["Erro_SP"] = out["TRet"] - out["SP"]

    # potência
    if "P_total" not in out or out["P_total"].isna().all():
        p1 = out["P_C1"] if "P_C1" in out else 0.0
        p2 = out["P_C2"] if "P_C2" in out else 0.0
        out["P_total"] = pd.to_numeric(p1, errors="coerce").fillna(0.0) + \
            pd.to_numeric(p2, errors="coerce").fillna(0.0)
    out["Indice_Efic"] = np.where(out["P_total"] > 0,
                                  100.0 * out["DeltaT"] / out["P_total"], np.nan)

    # ocupação
    if "taxa_ocupacao" not in out or out["taxa_ocupacao"].isna().all():
        if "N_pessoas" in out and capacidade_sala > 0:
            out["taxa_ocupacao"] = (out["N_pessoas"] / capacidade_sala).clip(0, 1)
        else:
            out["taxa_ocupacao"] = 0.0
    if "N_pessoas" not in out:
        out["N_pessoas"] = (out["taxa_ocupacao"] * capacidade_sala).round().astype(int)
    if "fase" not in out or out["fase"].isna().all():
        out["fase"] = _fase_heuristica(out["taxa_ocupacao"])

    # tempo
    out["dia"] = (out["_dt"].dt.normalize().rank(method="dense") - 1).astype(int)
    out["minuto_dia"] = out["_dt"].dt.hour * 60 + out["_dt"].dt.minute
    out["dow"] = out["_dt"].dt.weekday.map(lambda i: DOW_NOME[i])

    # taxas e contagens
    minutos = out["_dt"].diff().dt.total_seconds().div(60).replace(0, np.nan)
    out["Taxa_TRet"] = (out["TRet"].diff() / minutos).fillna(0.0)
    cont = _contagens_rolantes(out["estado"], out["_dt"])
    for k, v in cont.items():
        out[k] = v

    out["sala_id"] = sala_id
    # mantém só canônicas presentes
    cols = [c for c in CANONICAS if c in out.columns]
    return out[cols].reset_index(drop=True)


def validar(df: pd.DataFrame) -> Dict[str, object]:
    """Relatório de qualidade: faltantes, fora de faixa, cobertura temporal."""
    f = CONFIG_PADRAO.faixas
    faixas = {"TRet": f.TRet, "TIns": f.TIns, "TExt": f.TExt, "UR": f.UR, "SP": f.SP}
    rel: Dict[str, object] = {"n_linhas": int(len(df)), "fora_de_faixa": {}, "faltantes": {}}
    for col, (lo, hi) in faixas.items():
        if col in df:
            serie = pd.to_numeric(df[col], errors="coerce")
            fora = int(((serie < lo) | (serie > hi)).sum())
            falt = int(serie.isna().sum())
            if fora:
                rel["fora_de_faixa"][col] = fora
            if falt:
                rel["faltantes"][col] = falt
    faltam = [c for c in REQUERIDAS_MEDIDAS if c not in df.columns]
    rel["colunas_requeridas_ausentes"] = faltam
    rel["ok"] = not faltam and not rel["fora_de_faixa"]
    return rel
