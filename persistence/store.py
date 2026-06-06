"""
Historiador: persistência das duas camadas de dados + auditoria de decisões.

`SQLiteHistoriador` usa um único arquivo SQLite (transacional, zero-dependência).
Reaproveita `ingestion.schema` para exportar dados no formato CANÔNICO do pipeline
de ML — sem divergência de definição.

Cadência típica:
  - registrar_leitura(...)  a cada 5–10 s (amostra bruta);
  - registrar_ciclo(...)    a cada 60 s pelo Orquestrador (agrega o minuto + enriquece
                            com ocupação/diagnósticos + grava a decisão auditável).

Retenção: `podar(...)` remove brutos antigos (mantém agregados por mais tempo).
"""

from __future__ import annotations

import json
import sqlite3
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

from common.config import RELES_PARA_ESTADO
from common.history import AmostraHist, Contadores, JanelaHistorica
from common.schemas import ContextoOutput, FDDOutput, LeituraBruta, OcupacaoOutput, SaidaFinal

FMT = "%Y-%m-%d %H:%M:%S"


def _parse(ts: str) -> Optional[datetime]:
    try:
        return datetime.strptime(ts, FMT)
    except (ValueError, TypeError):
        return None


def _minuto(ts: str) -> str:
    dt = _parse(ts)
    return dt.replace(second=0).strftime(FMT) if dt else ts


# =========================================================================== #
# Interface
# =========================================================================== #
class Historiador(ABC):
    @abstractmethod
    def registrar_leitura(self, leitura: LeituraBruta,
                          contexto: Optional[ContextoOutput] = None) -> None: ...

    @abstractmethod
    def registrar_decisao(self, saida: SaidaFinal) -> None: ...

    @abstractmethod
    def registrar_ciclo(self, leitura: LeituraBruta, saida: SaidaFinal,
                        contexto: Optional[ContextoOutput] = None,
                        ocupacao: Optional[OcupacaoOutput] = None,
                        fdd: Optional[FDDOutput] = None) -> None: ...

    @abstractmethod
    def janela_recente(self, sala_id: str, minutos: float, agora: str) -> JanelaHistorica: ...

    @abstractmethod
    def fechar(self) -> None: ...


class NullHistoriador(Historiador):
    """No-op (usado quando a persistência está desativada)."""
    def registrar_leitura(self, leitura, contexto=None): pass
    def registrar_decisao(self, saida): pass
    def registrar_ciclo(self, leitura, saida, contexto=None, ocupacao=None, fdd=None): pass
    def janela_recente(self, sala_id, minutos, agora): return JanelaHistorica()
    def fechar(self): pass


# =========================================================================== #
# SQLite
# =========================================================================== #
class SQLiteHistoriador(Historiador):
    def __init__(self, caminho: str = "data/historico.db"):
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(caminho, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self._criar_tabelas()

    def _criar_tabelas(self) -> None:
        self.con.executescript(
            """
            CREATE TABLE IF NOT EXISTS leituras_raw (
                ts TEXT, sala_id TEXT, estado TEXT,
                TRet REAL, TIns REAL, TExt REAL, UR REAL, SP REAL,
                C1_ON INTEGER, C2_ON INTEGER,
                P_C1 REAL, P_C2 REAL, P_total REAL, DeltaT REAL, Erro_SP REAL,
                PRIMARY KEY (ts, sala_id)
            );
            CREATE TABLE IF NOT EXISTS agregados_1min (
                ts_min TEXT, sala_id TEXT, estado TEXT,
                TRet REAL, TIns REAL, TExt REAL, UR REAL, SP REAL,
                C1_ON INTEGER, C2_ON INTEGER, P_C1 REAL, P_C2 REAL,
                TRet_min REAL, TRet_max REAL, TRet_std REAL,
                DeltaT REAL, P_total REAL, energia_kWh REAL, Indice_Efic REAL,
                n_transicoes INTEGER, N_pessoas INTEGER, taxa_ocupacao REAL, fase TEXT,
                health_score INTEGER, diagnosticos_json TEXT,
                PRIMARY KEY (ts_min, sala_id)
            );
            CREATE TABLE IF NOT EXISTS decisoes (
                ts TEXT, sala_id TEXT, estado_atual TEXT, estado_recomendado TEXT,
                acao TEXT, pode_atuar INTEGER, confianca REAL,
                ai_rec_state INTEGER, reason_code INTEGER, block_reason INTEGER,
                valid_until_sec INTEGER, health_score INTEGER,
                diagnosticos_json TEXT, comando_json TEXT, explicacao TEXT,
                PRIMARY KEY (ts, sala_id)
            );
            CREATE INDEX IF NOT EXISTS idx_raw_sala_ts ON leituras_raw(sala_id, ts);
            CREATE INDEX IF NOT EXISTS idx_agg_sala_ts ON agregados_1min(sala_id, ts_min);
            CREATE INDEX IF NOT EXISTS idx_dec_sala_ts ON decisoes(sala_id, ts);
            """
        )
        self.con.commit()

    # ---------------------------------------------------------------- raw
    def registrar_leitura(self, leitura: LeituraBruta,
                          contexto: Optional[ContextoOutput] = None) -> None:
        estado = (contexto.estado_atual.value if contexto
                  else RELES_PARA_ESTADO[(bool(leitura.C1_ON), bool(leitura.C2_ON))])
        p1 = leitura.P_C1 or 0.0
        p2 = leitura.P_C2 or 0.0
        deltaT = (leitura.TRet - leitura.TIns
                  if leitura.TRet is not None and leitura.TIns is not None else None)
        erro = (leitura.TRet - leitura.SP
                if leitura.TRet is not None and leitura.SP is not None else None)
        self.con.execute(
            "INSERT OR REPLACE INTO leituras_raw VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (leitura.timestamp, leitura.sala_id, estado, leitura.TRet, leitura.TIns,
             leitura.TExt, leitura.UR, leitura.SP, int(bool(leitura.C1_ON)),
             int(bool(leitura.C2_ON)), p1, p2, p1 + p2, deltaT, erro))
        self.con.commit()

    # ---------------------------------------------------------------- decisão
    def registrar_decisao(self, saida: SaidaFinal) -> None:
        cmd = saida.comando_supervisorio
        self.con.execute(
            "INSERT OR REPLACE INTO decisoes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (saida.timestamp, saida.sala_id, saida.estado_atual.value,
             saida.estado_recomendado.value, saida.acao.value, int(saida.pode_atuar),
             saida.confianca, cmd.AI_REC_STATE, cmd.AI_REASON_CODE, cmd.AI_BLOCK_REASON,
             cmd.AI_VALID_UNTIL_SEC, cmd.AI_HEALTH_SCORE,
             json.dumps([d.model_dump() for d in saida.diagnosticos], ensure_ascii=False),
             saida.comando_supervisorio.model_dump_json(), saida.explicacao))
        self.con.commit()

    # ---------------------------------------------------------------- agregado + ciclo
    def registrar_ciclo(self, leitura, saida, contexto=None, ocupacao=None, fdd=None) -> None:
        self.registrar_leitura(leitura, contexto)
        self.registrar_decisao(saida)
        self._agregar_minuto(leitura.sala_id, _minuto(leitura.timestamp),
                             ocupacao, fdd, saida)

    def _agregar_minuto(self, sala_id: str, ts_min: str,
                        ocupacao: Optional[OcupacaoOutput],
                        fdd: Optional[FDDOutput], saida: Optional[SaidaFinal]) -> None:
        dt0 = _parse(ts_min)
        dt1 = (dt0 + timedelta(minutes=1)).strftime(FMT) if dt0 else ts_min
        rows = self.con.execute(
            "SELECT * FROM leituras_raw WHERE sala_id=? AND ts>=? AND ts<? ORDER BY ts",
            (sala_id, ts_min, dt1)).fetchall()
        if not rows:
            return

        def col(nome):
            return [r[nome] for r in rows if r[nome] is not None]

        def media(nome):
            v = col(nome)
            return sum(v) / len(v) if v else None

        trets = col("TRet")
        estados_seq = [r["estado"] for r in rows]
        n_trans = sum(1 for a, b in zip(estados_seq, estados_seq[1:]) if a != b)
        # estado dominante
        estado_dom = max(set(estados_seq), key=estados_seq.count) if estados_seq else None
        p_total = media("P_total") or 0.0
        deltaT = media("DeltaT")
        indice = (100.0 * deltaT / p_total) if (deltaT is not None and p_total > 0) else None
        energia = p_total * (len(rows) / 60.0)  # kWh proporcional às amostras do minuto

        def std(vals):
            if len(vals) < 2:
                return 0.0
            m = sum(vals) / len(vals)
            return (sum((x - m) ** 2 for x in vals) / (len(vals) - 1)) ** 0.5

        c1_dom = sum(r["C1_ON"] for r in rows) >= len(rows) / 2
        c2_dom = sum(r["C2_ON"] for r in rows) >= len(rows) / 2
        diag_json = (json.dumps([d.model_dump() for d in fdd.diagnosticos], ensure_ascii=False)
                     if fdd else None)
        health = fdd.health_score if fdd else None

        self.con.execute(
            """INSERT OR REPLACE INTO agregados_1min VALUES
               (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ts_min, sala_id, estado_dom, media("TRet"), media("TIns"), media("TExt"),
             media("UR"), media("SP"), int(c1_dom), int(c2_dom), media("P_C1"), media("P_C2"),
             (min(trets) if trets else None), (max(trets) if trets else None),
             std(trets), deltaT, p_total, energia, indice, n_trans,
             (ocupacao.N_pessoas_estimado if ocupacao else None),
             (ocupacao.taxa_ocupacao if ocupacao else None),
             (ocupacao.fase_sessao.value if ocupacao else None),
             health, diag_json))
        self.con.commit()

    # ---------------------------------------------------------------- janela (Skill 04)
    def janela_recente(self, sala_id: str, minutos: float, agora: str) -> JanelaHistorica:
        dt = _parse(agora)
        if dt is None:
            return JanelaHistorica()
        desde = (dt - timedelta(minutes=minutos)).strftime(FMT)
        rows = self.con.execute(
            "SELECT * FROM leituras_raw WHERE sala_id=? AND ts>=? AND ts<=? ORDER BY ts",
            (sala_id, desde, agora)).fetchall()
        amostras = [AmostraHist(
            timestamp=r["ts"], TRet=r["TRet"], TIns=r["TIns"], DeltaT=r["DeltaT"],
            P_total_kW=r["P_total"],
            Indice_Efic=(100.0 * r["DeltaT"] / r["P_total"]
                         if r["DeltaT"] is not None and r["P_total"] else None),
            estado=r["estado"]) for r in rows]
        # contadores (última hora)
        desde_h = (dt - timedelta(minutes=60)).strftime(FMT)
        rh = self.con.execute(
            "SELECT estado, C1_ON, C2_ON FROM leituras_raw "
            "WHERE sala_id=? AND ts>=? AND ts<=? ORDER BY ts",
            (sala_id, desde_h, agora)).fetchall()
        p1 = p2 = tr = 0
        for a, b in zip(rh, rh[1:]):
            if a["estado"] != b["estado"]:
                tr += 1
            if not a["C1_ON"] and b["C1_ON"]:
                p1 += 1
            if not a["C2_ON"] and b["C2_ON"]:
                p2 += 1
        return JanelaHistorica(
            amostras=amostras,
            contadores=Contadores(partidas_C1_h=p1, partidas_C2_h=p2, transicoes_estado_h=tr))

    # ---------------------------------------------------------------- export p/ ML
    def exportar_csv(self, caminho: str, capacidade_sala: int,
                     sala_id: Optional[str] = None,
                     desde: Optional[str] = None, ate: Optional[str] = None) -> int:
        """Exporta agregados_1min no formato CANÔNICO (reusa ingestion.schema.derivar)."""
        import pandas as pd
        from ingestion import schema

        q = "SELECT * FROM agregados_1min WHERE 1=1"
        params: list = []
        if sala_id:
            q += " AND sala_id=?"; params.append(sala_id)
        if desde:
            q += " AND ts_min>=?"; params.append(desde)
        if ate:
            q += " AND ts_min<=?"; params.append(ate)
        q += " ORDER BY ts_min"
        df = pd.read_sql_query(q, self.con, params=params)
        if df.empty:
            return 0
        base = pd.DataFrame({
            "timestamp": df["ts_min"], "TRet": df["TRet"], "TIns": df["TIns"],
            "TExt": df["TExt"], "UR": df["UR"], "SP": df["SP"],
            "C1_ON": df["C1_ON"].astype(bool), "C2_ON": df["C2_ON"].astype(bool),
            "P_C1": df["P_C1"], "P_C2": df["P_C2"], "N_pessoas": df["N_pessoas"],
            "taxa_ocupacao": df["taxa_ocupacao"], "fase": df["fase"]})
        base = schema.garantir_datetime(base)
        canon = schema.derivar(base, capacidade_sala=capacidade_sala,
                               sala_id=sala_id or "SALA")
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        canon.to_csv(caminho, index=False)
        return len(canon)

    # ---------------------------------------------------------------- retenção
    def podar(self, retencao_raw_dias: int = 30, retencao_agg_dias: int = 365,
              agora: Optional[str] = None) -> dict:
        ref = _parse(agora) if agora else datetime.now()
        corte_raw = (ref - timedelta(days=retencao_raw_dias)).strftime(FMT)
        corte_agg = (ref - timedelta(days=retencao_agg_dias)).strftime(FMT)
        n_raw = self.con.execute("DELETE FROM leituras_raw WHERE ts<?", (corte_raw,)).rowcount
        n_agg = self.con.execute("DELETE FROM agregados_1min WHERE ts_min<?", (corte_agg,)).rowcount
        self.con.commit()
        self.con.execute("VACUUM")
        return {"raw_removidos": n_raw, "agregados_removidos": n_agg}

    # ---------------------------------------------------------------- utilidades
    def contar(self) -> dict:
        def n(tab):
            return self.con.execute(f"SELECT COUNT(*) c FROM {tab}").fetchone()["c"]
        return {"leituras_raw": n("leituras_raw"), "agregados_1min": n("agregados_1min"),
                "decisoes": n("decisoes")}

    def fechar(self) -> None:
        self.con.close()
