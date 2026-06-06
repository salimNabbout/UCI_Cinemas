"""Testes da Skill 03 — Predição (modelo RC + riscos)."""

from common.schemas import EstadoOperacional, Features, OcupacaoOutput
from skills.skill03_prediction import PredictionSkill, PredicaoInput


def _entrada(**over) -> PredicaoInput:
    base = dict(
        sala_id="S", timestamp="t", estado_atual=EstadoOperacional.S1,
        features=Features(DeltaT=10.0, Erro_SP=3.0, Erro_abs_SP=3.0),
        ocupacao=OcupacaoOutput(N_pessoas_estimado=90, taxa_ocupacao=0.5,
                                confianca_ocupacao=0.6),
        TExt=33.0, TRet=27.0, SP=24.0, UR=60.0,
    )
    base.update(over)
    return PredicaoInput(**base)


def test_previsoes_para_quatro_estados():
    out = PredictionSkill().run(_entrada())
    assert set(out.previsoes_por_estado) == {"S0", "S1", "S2", "S3"}


def test_monotonicidade_capacidade():
    out = PredictionSkill().run(_entrada())
    p = out.previsoes_por_estado
    # mais capacidade => TRet menor (ou igual) no mesmo horizonte
    assert p["S0"].TRet_15min >= p["S1"].TRet_15min >= p["S2"].TRet_15min >= p["S3"].TRet_15min


def test_riscos_em_dominio():
    out = PredictionSkill().run(_entrada())
    for prev in out.previsoes_por_estado.values():
        assert 0.0 <= prev.risco_overshoot <= 1.0
        assert 0.0 <= prev.risco_saturacao <= 1.0
        assert prev.energia_30min_kWh >= 0
        assert prev.P_total_15min_kW >= 0


def test_s0_nao_resfria():
    # Em S0 (sem resfriamento) e clima quente, TRet não deve cair abaixo do inicial.
    out = PredictionSkill().run(_entrada(estado_atual=EstadoOperacional.S0))
    assert out.previsoes_por_estado["S0"].TRet_15min >= 27.0 - 0.5


def test_estado_bloqueado_nao_acionavel():
    out = PredictionSkill().run(_entrada(estados_bloqueados=["S2", "S3"]))
    assert out.previsoes_por_estado["S2"].acionavel is False
    assert out.previsoes_por_estado["S3"].acionavel is False
    assert out.previsoes_por_estado["S1"].acionavel is True


def test_confianca_cai_sem_dados():
    cheio = PredictionSkill().run(_entrada())
    sem = PredictionSkill().run(_entrada(TExt=None, TRet=None))
    assert sem.confianca_modelo < cheio.confianca_modelo


def test_preditor_ml_sobrescreve():
    class MLfake:
        def prever_serie(self, estado, contexto, horizontes):
            return {h: 20.0 for h in horizontes}
    out = PredictionSkill(preditor_ml=MLfake()).run(_entrada())
    assert out.previsoes_por_estado["S1"].TRet_15min == 20.0
    assert out.confianca_modelo >= 0.75
