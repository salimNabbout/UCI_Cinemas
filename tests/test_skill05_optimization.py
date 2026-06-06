"""Testes da Skill 05 — Otimização (função custo + regras obrigatórias)."""

from common.schemas import (
    Acao,
    Diagnostico,
    EstadoOperacional,
    FaseSessao,
    Features,
    OcupacaoOutput,
    PredicaoOutput,
    PrevisaoEstado,
    Severidade,
)
from skills.skill05_optimization import OptimizationSkill, OtimizacaoInput


def _prev(tret15, over=0.0, sat=0.0, energia=None, acionavel=True) -> PrevisaoEstado:
    return PrevisaoEstado(
        TRet_5min=tret15, TRet_10min=tret15, TRet_15min=tret15, TRet_30min=tret15,
        TRet_60min=tret15, P_total_15min_kW=energia or 0.0,
        energia_30min_kWh=(energia or 0.0) * 0.5, tempo_para_SP_min=10.0,
        risco_overshoot=over, risco_saturacao=sat, acionavel=acionavel)


def _previsoes(mapa) -> PredicaoOutput:
    return PredicaoOutput(previsoes_por_estado=mapa, confianca_modelo=0.7)


def _ocup(taxa=0.5, fase=FaseSessao.SESSAO_EM_ANDAMENTO) -> OcupacaoOutput:
    return OcupacaoOutput(N_pessoas_estimado=int(taxa * 100), taxa_ocupacao=taxa,
                          fase_sessao=fase, confianca_ocupacao=0.6)


def _inp(estado, prev_map, **over) -> OtimizacaoInput:
    base = dict(
        estado_atual=EstadoOperacional(estado), previsoes=_previsoes(prev_map),
        diagnosticos=[], features=Features(Erro_SP=2.0, Erro_abs_SP=2.0),
        ocupacao=_ocup(), SP=24.0, UR=55.0, TExt=30.0,
    )
    base.update(over)
    return OtimizacaoInput(**base)


def test_saturacao_alta_aumenta_capacidade():
    prev = {"S0": _prev(28, sat=1.0), "S1": _prev(27, sat=0.9, energia=7),
            "S2": _prev(25, sat=0.2, energia=14), "S3": _prev(24, sat=0.0, energia=21)}
    out = OptimizationSkill().run(_inp("S1", prev, ocupacao=_ocup(0.75)))
    assert out.acao == Acao.AUMENTAR_CAPACIDADE
    assert out.estado_recomendado in (EstadoOperacional.S2, EstadoOperacional.S3)


def test_overshoot_alto_reduz_capacidade():
    prev = {"S0": _prev(25, over=0.0), "S1": _prev(24, over=0.2, energia=7),
            "S2": _prev(22, over=0.9, energia=14), "S3": _prev(21, over=1.0, energia=21)}
    out = OptimizationSkill().run(_inp("S2", prev))
    assert out.acao == Acao.REDUZIR_CAPACIDADE
    assert out.estado_recomendado in (EstadoOperacional.S0, EstadoOperacional.S1)
    assert out.reason_code_sugerido == 500


def test_eletrico_critico_c2_inviabiliza_s2_s3():
    prev = {"S0": _prev(28, sat=1.0), "S1": _prev(27, sat=0.9, energia=7),
            "S2": _prev(25, sat=0.2, energia=14), "S3": _prev(24, sat=0.0, energia=21)}
    diag = [Diagnostico(codigo="F08", descricao="desbal corrente C2",
                        severidade=Severidade.ALTO, confianca=0.7, bloqueia_atuacao=True)]
    out = OptimizationSkill().run(_inp("S3", prev, diagnosticos=diag, ocupacao=_ocup(0.8)))
    assert out.custos["S2"] == float("inf")
    assert out.custos["S3"] == float("inf")
    assert out.estado_recomendado in (EstadoOperacional.S0, EstadoOperacional.S1)


def test_s3_restrito_sem_condicao_forte():
    # saturação alta mas sem condição que libere S3 (ocupação baixa, erro baixo, TExt baixo)
    prev = {"S0": _prev(26, sat=1.0), "S1": _prev(25.5, sat=0.9, energia=7),
            "S2": _prev(24.5, sat=0.65, energia=14), "S3": _prev(23.5, sat=0.0, energia=21)}
    out = OptimizationSkill().run(_inp(
        "S2", prev, ocupacao=_ocup(0.3), TExt=26.0,
        features=Features(Erro_SP=1.0, Erro_abs_SP=1.0)))
    assert out.estado_recomendado != EstadoOperacional.S3


def test_anti_ciclagem_mantem():
    # custos quase iguais => manter estado
    prev = {"S0": _prev(24.1, energia=0), "S1": _prev(24.0, energia=7),
            "S2": _prev(23.9, energia=14), "S3": _prev(23.8, energia=21)}
    out = OptimizationSkill().run(_inp(
        "S1", prev, features=Features(Erro_SP=0.0, Erro_abs_SP=0.0)))
    assert out.acao == Acao.MANTER_ESTADO


def test_bandas_preenchidas_c2_maior():
    prev = {"S0": _prev(26), "S1": _prev(25, energia=7),
            "S2": _prev(24, energia=14), "S3": _prev(23, energia=21)}
    out = OptimizationSkill().run(_inp("S1", prev))
    assert out.banda_C2 >= out.banda_C1 > 0
    assert out.c2_entry_offset > 0
