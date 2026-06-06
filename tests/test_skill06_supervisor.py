"""Testes da Skill 06 — Supervisão (modo seguro + comando)."""

from common.schemas import (
    Acao,
    ContextoOutput,
    EstadoOperacional,
    FDDOutput,
    Features,
    OcupacaoOutput,
    OtimizacaoOutput,
    PredicaoOutput,
    PrevisaoEstado,
    QualidadeDados,
)
from skills.skill06_supervisor import SupervisorSkill, SupervisaoInput, RestricoesPLC


def _previsoes() -> PredicaoOutput:
    p = PrevisaoEstado(TRet_15min=24.5, P_total_15min_kW=7.0, energia_30min_kWh=3.5,
                       tempo_para_SP_min=8.0)
    return PredicaoOutput(
        previsoes_por_estado={"S0": p, "S1": p, "S2": p, "S3": p},
        confianca_modelo=0.7)


def _contexto() -> ContextoOutput:
    return ContextoOutput(
        sala_id="S", timestamp="t", dados_validos=True, qualidade_dados=QualidadeDados.BOA,
        estado_atual=EstadoOperacional.S1, features=Features(DeltaT=11.0, P_total_kW=7.0))


def _otim(estado="S2", acao=Acao.AUMENTAR_CAPACIDADE, reason=302) -> OtimizacaoOutput:
    return OtimizacaoOutput(
        estado_recomendado=EstadoOperacional(estado), acao=acao,
        custos={"S0": 1, "S1": 0.5, "S2": 0.4, "S3": 0.6},
        confianca_otimizacao=0.7, reason_code_sugerido=reason,
        banda_C1=0.5, banda_C2=1.0, c2_entry_offset=1.5)


def _inp(**over) -> SupervisaoInput:
    base = dict(
        contexto=_contexto(),
        ocupacao=OcupacaoOutput(N_pessoas_estimado=120, taxa_ocupacao=0.7,
                                confianca_ocupacao=0.7),
        previsoes=_previsoes(), diagnosticos=FDDOutput(health_score=100),
        otimizacao=_otim(), restricoes_plc=RestricoesPLC(),
    )
    base.update(over)
    return SupervisaoInput(**base)


def test_atuacao_liberada_aplica_bandas():
    out = SupervisorSkill().run(_inp())
    assert out.pode_atuar is True
    c = out.comando_supervisorio
    assert c.AI_ENABLE is True
    assert c.AI_VALID_UNTIL_SEC > 0
    assert c.AI_REASON_CODE == 302
    assert c.AI_BANDA_C2 == 1.0 and c.AI_C2_ENTRY_OFFSET == 1.5


def test_alarme_critico_bloqueia():
    out = SupervisorSkill().run(_inp(restricoes_plc=RestricoesPLC(ALARME_CRITICO=True)))
    assert out.pode_atuar is False
    c = out.comando_supervisorio
    assert c.AI_ENABLE is False and c.AI_VALID_UNTIL_SEC == 0
    assert c.AI_BLOCK_REASON == 600
    # bandas zeradas em bloqueio
    assert c.AI_BANDA_C1 == 0 and c.AI_BANDA_C2 == 0 and c.AI_C2_ENTRY_OFFSET == 0


def test_baixa_confianca_bloqueia():
    otim = _otim()
    otim.confianca_otimizacao = 0.1
    prev = _previsoes()
    prev.confianca_modelo = 0.1
    out = SupervisorSkill().run(_inp(otimizacao=otim, previsoes=prev))
    assert out.pode_atuar is False
    assert out.comando_supervisorio.AI_BLOCK_REASON == 605


def test_tempo_minimo_bloqueia():
    out = SupervisorSkill().run(_inp(restricoes_plc=RestricoesPLC(tempo_minimo_ok=False)))
    assert out.pode_atuar is False
    assert out.comando_supervisorio.AI_BLOCK_REASON == 602


def test_recomenda_manter_em_bloqueio():
    out = SupervisorSkill().run(_inp(restricoes_plc=RestricoesPLC(watchdog_ok=False)))
    assert out.estado_recomendado == out.estado_atual
    assert out.acao == Acao.BLOQUEAR_RECOMENDACAO
    assert out.comando_supervisorio.AI_BLOCK_REASON == 604
