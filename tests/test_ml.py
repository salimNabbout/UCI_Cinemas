"""Testes do pipeline de ML (dados sintéticos, dataset, baselines, treino, preditor)."""

import math

import pytest

from common.schemas import EstadoOperacional, FaseSessao, Features, OcupacaoOutput
from ml.baselines import construir_baselines
from ml.dataset import HORIZONTES, montar_supervisionado, passos_estado_constante, walk_forward
from ml.predictor import CFPreditor, MLPreditor, _rc_integrar
from ml.synthetic import ParamsSinteticos, gerar
from ml.train import treinar
from ml.train_cf import treinar_cf
from skills.skill03_prediction import PredictionSkill, PredicaoInput


@pytest.fixture(scope="module")
def df_pequeno():
    # 8 dias: rápido e suficiente p/ walk-forward.
    return gerar(ParamsSinteticos(n_dias=8), seed=7)


def test_geracao_deterministica(df_pequeno):
    df2 = gerar(ParamsSinteticos(n_dias=8), seed=7)
    assert len(df_pequeno) == 8 * 1440
    assert df_pequeno["TRet"].iloc[100] == df2["TRet"].iloc[100]
    assert set(df_pequeno["estado"].unique()) <= {"S0", "S1", "S2", "S3"}


def test_supervisionado_sem_nan(df_pequeno):
    sup = montar_supervisionado(df_pequeno)
    for h in HORIZONTES:
        assert f"y_TRet_{h}" in sup.columns
        assert sup[f"y_TRet_{h}"].notna().all()
    assert sup["y_P_15"].notna().all()


def test_walk_forward_sem_vazamento(df_pequeno):
    sup = montar_supervisionado(df_pequeno)
    folds = list(walk_forward(sup, min_dias_treino=3))
    assert len(folds) >= 1
    for treino, teste, dia in folds:
        assert treino["dia"].max() < dia            # treino só no passado
        assert (teste["dia"] == dia).all()


def test_baselines_estrutura(df_pequeno):
    bl = construir_baselines(df_pequeno)
    assert len(bl.segmentos) > 0
    s = next(iter(bl.segmentos.values()))
    assert s.n_amostras > 0
    assert 0.0 <= s.prob_overshoot <= 1.0
    assert 0.0 <= s.prob_saturacao <= 1.0


def test_treino_e_metricas(df_pequeno):
    bundle = treinar(df_pequeno, min_dias_treino=3)
    assert set(bundle["modelos_TRet"]) == set(HORIZONTES)
    m15 = bundle["metricas"]["TRet"][15]["ml"]["MAE"]
    assert math.isfinite(m15) and m15 >= 0
    # ML deve ser competitivo/melhor que o físico a 15 min
    fis15 = bundle["metricas"]["TRet"][15]["fisico"]["MAE"]
    assert m15 <= fis15 * 1.2


def test_preditor_pluga_na_skill03(df_pequeno):
    bundle = treinar(df_pequeno, min_dias_treino=3)
    pred = MLPreditor(bundle)
    entrada = PredicaoInput(
        sala_id="S", timestamp="2026-01-19 21:30:00", estado_atual=EstadoOperacional.S1,
        features=Features(DeltaT=9.0, Erro_SP=2.0, Erro_abs_SP=2.0, P_total_kW=7.0),
        ocupacao=OcupacaoOutput(N_pessoas_estimado=140, taxa_ocupacao=0.78,
                                fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO,
                                confianca_ocupacao=0.7),
        TExt=34.0, TRet=26.5, SP=24.0, UR=68.0)
    out = PredictionSkill(preditor_ml=pred).run(entrada)
    assert set(out.previsoes_por_estado) == {"S0", "S1", "S2", "S3"}
    assert out.confianca_modelo >= 0.75   # ML acoplado eleva confiança


# ----------------------- modelos contrafactuais por estado ----------------------- #
@pytest.fixture(scope="module")
def bundle_cf(df_pequeno):
    # min_amostras baixo p/ garantir modelos em dataset pequeno.
    return treinar_cf(df_pequeno, min_dias_treino=3, min_amostras=50)


def test_passos_estado_constante_basico():
    import pandas as pd
    df = pd.DataFrame({"estado": ["S1", "S1", "S1", "S2", "S2"]})
    k = passos_estado_constante(df)
    assert list(k) == [2, 1, 0, 1, 0]


def test_cf_estrutura_e_suporte(bundle_cf):
    assert bundle_cf["tipo"] == "contrafactual_por_estado"
    assert "suporte" in bundle_cf and bundle_cf["guard_feats"]
    # ao menos um estado com modelos treinados
    assert any(bundle_cf["modelos"][S] for S in ("S0", "S1", "S2", "S3"))


def _ctx(TRet, TExt=33.0, taxa=0.6, estado=EstadoOperacional.S1):
    return PredicaoInput(
        sala_id="S", timestamp="2026-01-19 21:30:00", estado_atual=estado,
        features=Features(DeltaT=9.0, Erro_SP=TRet - 24.0, Erro_abs_SP=abs(TRet - 24.0),
                          P_total_kW=7.0),
        ocupacao=OcupacaoOutput(N_pessoas_estimado=int(taxa * 180), taxa_ocupacao=taxa,
                                fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO,
                                confianca_ocupacao=0.7),
        TExt=TExt, TRet=TRet, SP=24.0, UR=65.0)


def test_cf_guarda_suporte_usa_fisico_fora_do_dominio(bundle_cf):
    cf = CFPreditor(bundle_cf)
    ctx = _ctx(TRet=39.0, TExt=42.0, taxa=0.99)   # claramente fora de suporte
    out = cf.prever_serie("S0", ctx, HORIZONTES)
    # deve igualar o modelo físico (fallback)
    for h in HORIZONTES:
        assert abs(out[h] - _rc_integrar("S0", ctx, h)) < 1e-6


def test_cf_ordenacao_fisica_fora_do_dominio(bundle_cf):
    cf = CFPreditor(bundle_cf)
    ctx = _ctx(TRet=39.0, TExt=42.0, taxa=0.99)   # fallback físico p/ todos
    p = {e: cf.prever_serie(e, ctx, [15])[15] for e in ("S0", "S1", "S2", "S3")}
    # física: mais capacidade => TRet menor
    assert p["S0"] >= p["S1"] >= p["S2"] >= p["S3"]
