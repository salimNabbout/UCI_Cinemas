"""Testes do dashboard de auditoria (geração de HTML a partir do historiador)."""

from datetime import datetime, timedelta

import pytest

from common.schemas import FaseSessao, LeituraBruta
from dashboard import gerar_html
from dashboard.svg import bar_chart, line_chart
from orchestrator import Orquestrador
from persistence import SQLiteHistoriador
from skills.skill02_occupancy import OcupacaoInput


@pytest.fixture
def db_populado(tmp_path):
    h = SQLiteHistoriador(str(tmp_path / "h.db"))
    orq = Orquestrador(historiador=h)
    base = datetime(2026, 1, 5, 20, 0, 0)
    for i in range(12):
        ts = (base + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
        tret = 27.0 - 0.05 * i if i < 8 else 999.0  # alguns ciclos com sensor inválido
        L = LeituraBruta(timestamp=ts, sala_id="SALA_03", TRet=tret, TIns=15.5,
                         TExt=33.0, UR=62.0, SP=24.0, P_C1=7.0, S_C1=7.4, C1_ON=True,
                         tempo_C1_ligada_s=900)
        ocup = OcupacaoInput(sala_id="SALA_03", timestamp=ts, capacidade_sala=180,
                             ingressos_vendidos=150,
                             fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO, TRet=27.0, UR=62.0)
        orq.executar_ciclo(L, ocupacao_input=ocup)
    yield h
    h.fechar()


def test_svg_helpers_geram_svg():
    s = line_chart([{"label": "x", "color": "#000", "values": [1.0, 2.0, None, 3.0]}],
                   titulo="t", x_labels=["a", "b", "c", "d"])
    assert s.startswith("<svg") and "polyline" in s
    b = bar_chart(["S0", "S1"], [3, 5], titulo="estados")
    assert b.startswith("<svg") and "rect" in b


def test_svg_vazio_nao_quebra():
    assert "sem dados" in line_chart([{"label": "x", "color": "#000", "values": [None]}],
                                     titulo="t")
    assert "sem dados" in bar_chart([], [], titulo="t")


def test_gera_html_com_kpis_e_secoes(db_populado):
    html = gerar_html(db_populado.con, sala_id="SALA_03", gerado_em="2026-06-06 10:00:00")
    assert "<!DOCTYPE html>" in html
    assert "Painel de Auditoria" in html
    assert "SALA_03" in html
    # KPIs e seções presentes
    for termo in ("Decisões", "Conforto", "Energia", "Reason codes",
                  "Estados recomendados", "Diagnósticos FDD", "Últimas decisões"):
        assert termo in html
    # houve bloqueios (sensor inválido) -> badge blk
    assert "blk" in html


def test_gera_html_periodo_vazio_nao_quebra(db_populado):
    html = gerar_html(db_populado.con, sala_id="INEXISTENTE")
    assert "<!DOCTYPE html>" in html
    assert "sem decisões no período" in html
