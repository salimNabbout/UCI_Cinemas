"""Testes da Skill 04 — FDD (matriz completa + inferência)."""

from common.history import (
    AmostraHist,
    BaselineSegmento,
    Baselines,
    Contadores,
    JanelaHistorica,
    chave_segmento,
)
from common.schemas import (
    EstadoOperacional,
    FaseSessao,
    Features,
    NivelRisco,
    OcupacaoOutput,
    Severidade,
)
from skills.skill04_fdd import FDDSkill, FDDInput


def _ocup(taxa=0.5, fase=FaseSessao.SESSAO_EM_ANDAMENTO) -> OcupacaoOutput:
    return OcupacaoOutput(N_pessoas_estimado=int(taxa * 100), taxa_ocupacao=taxa,
                          fase_sessao=fase, confianca_ocupacao=0.6)


def _base(**f) -> FDDInput:
    base = dict(
        sala_id="S", timestamp="2026-06-06 20:15:00",
        estado_atual=EstadoOperacional.S1, features=Features(),
        ocupacao=_ocup(), C1_ON=True, C2_ON=False,
        TExt=30.0, UR=55.0, TRet=26.0, SP=24.0,
    )
    base.update(f)
    return FDDInput(**base)


def test_eletrico_critico_c2_bloqueia_e_infere():
    feats = Features(Desbal_V_C2=3.0, Desbal_I_C2=8.0, Imed_C2=42.0, P_total_kW=14.0)
    out = FDDSkill().run(_base(C2_ON=True, features=feats,
                               estado_atual=EstadoOperacional.S2))
    cods = {d.codigo for d in out.diagnosticos}
    assert {"F07", "F08"} <= cods
    assert all(d.bloqueia_atuacao for d in out.diagnosticos if d.codigo in {"F07", "F08"})
    assert any("C2" in i for i in out.inferencias)
    assert out.risco_manutencao in (NivelRisco.ALTO, NivelRisco.CRITICO)


def test_f17_isolado_eh_contexto_nao_falha():
    feats = Features(Erro_SP=2.0, Erro_abs_SP=2.0, P_total_kW=7.0, DeltaT=8.0)
    out = FDDSkill().run(_base(TExt=36.0, UR=70.0, features=feats))
    cods = {d.codigo for d in out.diagnosticos}
    assert "F17" in cods
    # sem outras falhas reais -> deve haver inferência de contexto e health alto
    assert any("F17" in i and "NAO" in i.upper() for i in out.inferencias)
    assert out.health_score == 100  # informativo não penaliza


def test_f03_baixa_vazao_com_janela():
    # DeltaT alto, erro alto, TRet não caiu nos últimos 15 min
    feats = Features(DeltaT=12.5, Erro_SP=2.0, Erro_abs_SP=2.0)
    hist = JanelaHistorica(amostras=[
        AmostraHist(timestamp="2026-06-06 20:05:00", TRet=26.2),
        AmostraHist(timestamp="2026-06-06 20:10:00", TRet=26.1),
    ])
    out = FDDSkill().run(_base(features=feats, TRet=26.0, historico=hist))
    assert "F03" in {d.codigo for d in out.diagnosticos}


def test_f04_deltat_instavel():
    hist = JanelaHistorica(amostras=[
        AmostraHist(timestamp="2026-06-06 20:07:00", DeltaT=6.0),
        AmostraHist(timestamp="2026-06-06 20:11:00", DeltaT=11.0),
    ])
    out = FDDSkill().run(_base(historico=hist))
    assert "F04" in {d.codigo for d in out.diagnosticos}


def test_ciclagem_c2_mais_rigorosa():
    out = FDDSkill().run(_base(partidas_C2_h=5))  # limite C2 = 4
    d = {x.codigo: x for x in out.diagnosticos}
    assert "F14" in d and d["F14"].severidade == Severidade.ALTO


def test_baseline_eficiencia_e_tempo():
    chave = chave_segmento("S1", 30.0, 55.0, 0.5, FaseSessao.SESSAO_EM_ANDAMENTO)
    bl = Baselines(segmentos={chave: BaselineSegmento(
        indice_efic_medio=200.0, tempo_para_SP_medio_min=10.0, n_amostras=50)})
    out = FDDSkill().run(_base(baselines=bl, indice_efic_dia=150.0,  # 75% < 85%
                               tempo_para_SP_atual_min=14.0))         # 140% > 125%
    cods = {d.codigo for d in out.diagnosticos}
    assert "F19" in cods and "F20" in cods
    assert any("progressiva" in i for i in out.inferencias)


def test_sem_problemas_health_100():
    feats = Features(DeltaT=11.0, Erro_SP=0.2, Erro_abs_SP=0.2, P_total_kW=7.0,
                     FP_C1=0.95, Desbal_V_C1=0.5, Desbal_I_C1=2.0, Imed_C1=12.0)
    out = FDDSkill().run(_base(features=feats))
    assert out.health_score == 100
    assert out.risco_manutencao == NivelRisco.BAIXO
