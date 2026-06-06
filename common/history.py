"""
Histórico (janelas temporais) e baselines por condição operacional.

Usado por Skills que precisam de contexto temporal:
- Skill 04 (FDD): F03/F04 (janelas), F19/F20 (comparação com baseline).
- Skill 03 (Predição): histórico recente como feature.

Convenção temporal: cada amostra carrega seu próprio `timestamp`
("YYYY-MM-DD HH:MM:SS"). As janelas são calculadas relativas a um `agora` (o
timestamp da leitura atual), evitando dependência de relógio do processo.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from common.schemas import EstadoOperacional, FaseSessao

FMT = "%Y-%m-%d %H:%M:%S"


def _parse(ts: str) -> Optional[datetime]:
    try:
        return datetime.strptime(ts, FMT)
    except (ValueError, TypeError):
        return None


def minutos_entre(ts_antigo: str, ts_agora: str) -> Optional[float]:
    a, b = _parse(ts_antigo), _parse(ts_agora)
    if a is None or b is None:
        return None
    return (b - a).total_seconds() / 60.0


# ---------------------------------------------------------------------------
# Amostras e janela histórica
# ---------------------------------------------------------------------------
class AmostraHist(BaseModel):
    timestamp: str
    TRet: Optional[float] = None
    TIns: Optional[float] = None
    DeltaT: Optional[float] = None
    P_total_kW: Optional[float] = None
    Indice_Efic: Optional[float] = None
    estado: Optional[str] = None


class Contadores(BaseModel):
    partidas_C1_h: int = 0
    partidas_C2_h: int = 0
    transicoes_estado_h: int = 0


class JanelaHistorica(BaseModel):
    """Buffer de amostras recentes ordenadas (mais antigas primeiro)."""
    amostras: List[AmostraHist] = Field(default_factory=list)
    contadores: Contadores = Field(default_factory=Contadores)

    def na_janela(self, minutos: float, agora: str) -> List[AmostraHist]:
        """Amostras dentro dos últimos `minutos` relativos a `agora`."""
        out: List[AmostraHist] = []
        for a in self.amostras:
            dt = minutos_entre(a.timestamp, agora)
            if dt is not None and 0 <= dt <= minutos:
                out.append(a)
        return out

    def valores(self, campo: str, minutos: float, agora: str) -> List[float]:
        vals = []
        for a in self.na_janela(minutos, agora):
            v = getattr(a, campo, None)
            if v is not None:
                vals.append(float(v))
        return vals


# ---------------------------------------------------------------------------
# Baselines por segmento operacional (spec §16)
# ---------------------------------------------------------------------------
def bin_TExt(t: Optional[float]) -> str:
    if t is None:
        return "na"
    if t < 24:
        return "lt24"
    if t < 28:
        return "24_28"
    if t < 32:
        return "28_32"
    if t < 36:
        return "32_36"
    return "gt36"


def bin_UR(u: Optional[float]) -> str:
    if u is None:
        return "na"
    if u < 50:
        return "lt50"
    if u < 60:
        return "50_60"
    if u < 70:
        return "60_70"
    return "gt70"


def bin_ocupacao(taxa: Optional[float]) -> str:
    if taxa is None:
        return "na"
    pct = taxa * 100 if taxa <= 1.0 else taxa
    if pct < 20:
        return "0_20"
    if pct < 50:
        return "20_50"
    if pct < 80:
        return "50_80"
    return "80_100"


def bin_fase(fase: Optional[FaseSessao]) -> str:
    mapa = {
        FaseSessao.SALA_VAZIA: "pre",
        FaseSessao.ENTRADA_PUBLICO: "entrada",
        FaseSessao.INICIO_SESSAO: "sessao",
        FaseSessao.SESSAO_EM_ANDAMENTO: "sessao",
        FaseSessao.SAIDA_PUBLICO: "saida",
        FaseSessao.LIMPEZA: "limpeza",
        FaseSessao.MANUTENCAO: "manutencao",
    }
    return mapa.get(fase, "na")


def chave_segmento(estado: str, TExt: Optional[float], UR: Optional[float],
                   taxa_ocup: Optional[float], fase: Optional[FaseSessao]) -> str:
    return "|".join([estado, bin_TExt(TExt), bin_UR(UR),
                     bin_ocupacao(taxa_ocup), bin_fase(fase)])


class BaselineSegmento(BaseModel):
    deltaT_medio: Optional[float] = None
    p_total_medio_kW: Optional[float] = None
    indice_efic_medio: Optional[float] = None
    tempo_para_SP_medio_min: Optional[float] = None
    taxa_TRet_media: Optional[float] = None
    partidas_h_medias: Optional[float] = None
    prob_overshoot: Optional[float] = None
    prob_saturacao: Optional[float] = None
    health_medio: Optional[float] = None
    n_amostras: int = 0


class Baselines(BaseModel):
    """Mapa chave_segmento -> baseline. `buscar` faz lookup com fallbacks."""
    segmentos: Dict[str, BaselineSegmento] = Field(default_factory=dict)

    def buscar(self, estado: str, TExt: Optional[float], UR: Optional[float],
               taxa_ocup: Optional[float], fase: Optional[FaseSessao]
               ) -> Optional[BaselineSegmento]:
        chave = chave_segmento(estado, TExt, UR, taxa_ocup, fase)
        if chave in self.segmentos:
            return self.segmentos[chave]
        # Fallback progressivo: relaxa fase, depois ocupação.
        relax_fase = "|".join([estado, bin_TExt(TExt), bin_UR(UR),
                               bin_ocupacao(taxa_ocup), "na"])
        if relax_fase in self.segmentos:
            return self.segmentos[relax_fase]
        # Fallback por estado apenas (qualquer segmento daquele estado).
        candidatos = [b for k, b in self.segmentos.items() if k.startswith(estado + "|")]
        if candidatos:
            # média simples dos candidatos
            return _media_baselines(candidatos)
        return None


def _media_baselines(bs: List[BaselineSegmento]) -> BaselineSegmento:
    def avg(campo: str) -> Optional[float]:
        vals = [getattr(b, campo) for b in bs if getattr(b, campo) is not None]
        return sum(vals) / len(vals) if vals else None
    return BaselineSegmento(
        deltaT_medio=avg("deltaT_medio"),
        p_total_medio_kW=avg("p_total_medio_kW"),
        indice_efic_medio=avg("indice_efic_medio"),
        tempo_para_SP_medio_min=avg("tempo_para_SP_medio_min"),
        taxa_TRet_media=avg("taxa_TRet_media"),
        partidas_h_medias=avg("partidas_h_medias"),
        prob_overshoot=avg("prob_overshoot"),
        prob_saturacao=avg("prob_saturacao"),
        health_medio=avg("health_medio"),
        n_amostras=sum(b.n_amostras for b in bs),
    )
