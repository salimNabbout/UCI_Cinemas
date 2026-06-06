"""
Construtor de baselines por condição operacional a partir do histórico.

Segmenta por (estado × bin TExt × bin UR × bin ocupação × bin fase) e calcula:
DeltaT médio, P_total médio, Indice_Efic médio, tempo_para_SP médio, taxa_TRet média,
partidas/h médias, prob. de overshoot/saturação, n_amostras.

Esses baselines alimentam a Skill 04 (F19/F20) e contextualizam consumo/desempenho.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from common.config import CONFIG_PADRAO
from common.history import (
    BaselineSegmento,
    Baselines,
    bin_fase,
    bin_ocupacao,
    bin_TExt,
    bin_UR,
)
from common.schemas import FaseSessao

_FASE_ENUM = {
    "sala_vazia": FaseSessao.SALA_VAZIA, "entrada_publico": FaseSessao.ENTRADA_PUBLICO,
    "inicio_sessao": FaseSessao.INICIO_SESSAO,
    "sessao_em_andamento": FaseSessao.SESSAO_EM_ANDAMENTO,
    "saida_publico": FaseSessao.SAIDA_PUBLICO, "limpeza": FaseSessao.LIMPEZA,
    "manutencao": FaseSessao.MANUTENCAO,
}


def _tempo_para_sp_por_linha(df: pd.DataFrame) -> np.ndarray:
    """Para cada minuto, minutos até TRet<=SP olhando à frente no MESMO dia (cap 60)."""
    tempos = np.full(len(df), np.nan)
    idx = 0
    for _, g in df.groupby("dia"):
        tret = g["TRet"].to_numpy()
        sp = g["SP"].to_numpy()
        n = len(g)
        for i in range(n):
            if tret[i] <= sp[i]:
                tempos[idx + i] = 0.0
                continue
            achou = False
            for j in range(i + 1, min(i + 61, n)):
                if tret[j] <= sp[j]:
                    tempos[idx + i] = j - i
                    achou = True
                    break
            if not achou:
                tempos[idx + i] = 60.0
        idx += n
    return tempos


def construir_baselines(df: pd.DataFrame) -> Baselines:
    cfg = CONFIG_PADRAO.conforto
    d = df.copy()
    d["_ttsp"] = _tempo_para_sp_por_linha(d)
    d["_chave"] = [
        "|".join([row.estado, bin_TExt(row.TExt), bin_UR(row.UR),
                  bin_ocupacao(row.taxa_ocupacao),
                  bin_fase(_FASE_ENUM.get(row.fase))])
        for row in d.itertuples()
    ]
    d["_over"] = (d["TRet"] < (d["SP"] - cfg.limite_overshoot_C)).astype(float)
    d["_sat"] = (d["TRet"] > (d["SP"] + cfg.limite_saturacao_C)).astype(float)
    d["_partidas"] = d["partidas_C1_h"] + d["partidas_C2_h"]

    segmentos = {}
    for chave, g in d.groupby("_chave"):
        efic = g["Indice_Efic"].dropna()
        segmentos[chave] = BaselineSegmento(
            deltaT_medio=float(g["DeltaT"].mean()),
            p_total_medio_kW=float(g["P_total"].mean()),
            indice_efic_medio=float(efic.mean()) if len(efic) else None,
            tempo_para_SP_medio_min=float(g["_ttsp"].mean()),
            taxa_TRet_media=float(g["Taxa_TRet"].mean()),
            partidas_h_medias=float(g["_partidas"].mean()),
            prob_overshoot=float(g["_over"].mean()),
            prob_saturacao=float(g["_sat"].mean()),
            health_medio=None,
            n_amostras=int(len(g)),
        )
    return Baselines(segmentos=segmentos)
