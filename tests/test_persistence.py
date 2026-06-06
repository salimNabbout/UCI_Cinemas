"""Testes da persistência/historização (SQLite)."""

from datetime import datetime, timedelta

import pytest

from common.schemas import FaseSessao, LeituraBruta
from orchestrator import Orquestrador
from persistence import SQLiteHistoriador
from skills.skill02_occupancy import OcupacaoInput


@pytest.fixture
def hist(tmp_path):
    h = SQLiteHistoriador(str(tmp_path / "h.db"))
    yield h
    h.fechar()


def _leitura(ts, tret=26.0, c1=True, c2=False) -> LeituraBruta:
    return LeituraBruta(
        timestamp=ts, sala_id="SALA_03", TRet=tret, TIns=tret - 11.0, TExt=31.0,
        UR=58.0, SP=24.0, P_C1=7.0 if c1 else 0.0, S_C1=7.3, P_C2=14.0 if c2 else 0.0,
        C1_ON=c1, C2_ON=c2, AUTO=True, PERMISSAO_GERAL=True)


def test_registrar_leitura_e_contar(hist):
    hist.registrar_leitura(_leitura("2026-01-05 20:00:00"))
    hist.registrar_leitura(_leitura("2026-01-05 20:00:10"))
    c = hist.contar()
    assert c["leituras_raw"] == 2


def test_ciclo_persiste_tudo(hist):
    leitura = _leitura("2026-01-05 20:15:00")
    ocup = OcupacaoInput(sala_id="SALA_03", timestamp=leitura.timestamp,
                         capacidade_sala=180, ingressos_vendidos=150,
                         fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO, TRet=26.0, UR=58.0)
    orq = Orquestrador(historiador=hist)
    saida = orq.executar_ciclo(leitura, ocupacao_input=ocup)
    c = hist.contar()
    assert c["leituras_raw"] >= 1
    assert c["decisoes"] == 1
    assert c["agregados_1min"] == 1
    # decisão auditável recuperável
    row = hist.con.execute("SELECT * FROM decisoes").fetchone()
    assert row["sala_id"] == "SALA_03"
    assert row["reason_code"] == saida.comando_supervisorio.AI_REASON_CODE


def test_bloqueio_persiste_decisao(hist):
    orq = Orquestrador(historiador=hist)
    orq.executar_ciclo(_leitura("2026-01-05 20:16:00", tret=999.0))  # sensor inválido
    c = hist.contar()
    assert c["decisoes"] == 1
    row = hist.con.execute("SELECT pode_atuar, block_reason FROM decisoes").fetchone()
    assert row["pode_atuar"] == 0
    assert row["block_reason"] != 0


def test_janela_recente_para_fdd(hist):
    base = datetime(2026, 1, 5, 20, 0, 0)
    for i in range(20):
        ts = (base + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
        hist.registrar_leitura(_leitura(ts, tret=26.0 - 0.05 * i))
    agora = (base + timedelta(minutes=19)).strftime("%Y-%m-%d %H:%M:%S")
    jan = hist.janela_recente("SALA_03", 15.0, agora)
    assert len(jan.amostras) >= 14          # ~15 min de amostras
    assert all(a.TRet is not None for a in jan.amostras)


def test_agregado_e_export_canonico(hist, tmp_path):
    base = datetime(2026, 1, 5, 20, 0, 0)
    # dois minutos com várias amostras cada + transição de estado
    for i in range(120):
        ts = (base + timedelta(seconds=10 * i)).strftime("%Y-%m-%d %H:%M:%S")
        c1 = i % 12 < 6                      # alterna p/ gerar transições
        hist.registrar_leitura(_leitura(ts, tret=25.5, c1=c1))
    hist._agregar_minuto("SALA_03", "2026-01-05 20:00:00", None, None, None)
    assert hist.contar()["agregados_1min"] >= 1
    saida = tmp_path / "exp.csv"
    n = hist.exportar_csv(str(saida), capacidade_sala=180, sala_id="SALA_03")
    assert n >= 1
    import pandas as pd
    df = pd.read_csv(saida)
    for col in ("estado", "DeltaT", "P_total", "taxa_ocupacao", "Indice_Efic"):
        assert col in df.columns


def test_podar_retencao(hist):
    hist.registrar_leitura(_leitura("2025-01-01 20:00:00"))   # antigo
    hist.registrar_leitura(_leitura("2026-06-06 20:00:00"))   # recente
    res = hist.podar(retencao_raw_dias=30, agora="2026-06-06 20:05:00")
    assert res["raw_removidos"] == 1
    assert hist.contar()["leituras_raw"] == 1
