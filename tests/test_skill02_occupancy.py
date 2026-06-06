"""Testes da Skill 02 — Ocupação (modelo híbrido)."""

from common.schemas import FaseSessao, FonteEstimativa
from skills.skill02_occupancy import OccupancySkill, OcupacaoInput


def test_medicao_direta_tem_prioridade():
    out = OccupancySkill().run(OcupacaoInput(
        sala_id="S", timestamp="t", capacidade_sala=200, ingressos_vendidos=100,
        N_pessoas_medido=120, fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO))
    assert out.N_pessoas_estimado == 120
    assert out.fonte_estimativa == FonteEstimativa.SENSOR_DIRETO
    assert out.confianca_ocupacao >= 0.85


def test_bilheteria_com_fator_e_presenca():
    out = OccupancySkill().run(OcupacaoInput(
        sala_id="S", timestamp="t", capacidade_sala=200, ingressos_vendidos=100,
        fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO))
    # 100 * 0.85 * 1.0 (sessão) = 85
    assert 80 <= out.N_pessoas_estimado <= 90
    assert out.fonte_estimativa == FonteEstimativa.BILHETERIA


def test_inferir_fase_pela_agenda():
    # 19:30, sessão começa 20:00 -> entrada de público (dentro de 20 min? não: 30 min antes)
    out = OccupancySkill().run(OcupacaoInput(
        sala_id="S", timestamp="t", capacidade_sala=200, ingressos_vendidos=100,
        horario_atual="19:45", horario_inicio_sessao="20:00", horario_fim_sessao="22:00"))
    assert out.fase_sessao == FaseSessao.ENTRADA_PUBLICO
    out2 = OccupancySkill().run(OcupacaoInput(
        sala_id="S", timestamp="t", capacidade_sala=200, ingressos_vendidos=100,
        horario_atual="21:00", horario_inicio_sessao="20:00", horario_fim_sessao="22:00"))
    assert out2.fase_sessao == FaseSessao.SESSAO_EM_ANDAMENTO


def test_correcao_termica_eleva_estimativa():
    base = dict(sala_id="S", timestamp="t", capacidade_sala=200, ingressos_vendidos=100,
                fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO)
    sem = OccupancySkill().run(OcupacaoInput(**base))
    com = OccupancySkill().run(OcupacaoInput(**base, Taxa_TRet=0.3, Taxa_UR=0.4))
    assert com.N_pessoas_estimado > sem.N_pessoas_estimado
    assert com.fonte_estimativa == FonteEstimativa.ESTIMATIVA_HIBRIDA


def test_suavizacao_temporal_ema():
    out = OccupancySkill().run(OcupacaoInput(
        sala_id="S", timestamp="t", capacidade_sala=200, ingressos_vendidos=200,
        fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO,
        N_pessoas_anterior=50, alpha_suavizacao=0.5))
    # entre 50 (anterior) e ~170 (novo) -> suavizado
    assert 50 < out.N_pessoas_estimado < 170


def test_limite_capacidade():
    out = OccupancySkill().run(OcupacaoInput(
        sala_id="S", timestamp="t", capacidade_sala=100, ingressos_vendidos=500,
        fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO))
    assert out.N_pessoas_estimado <= 100
    assert out.taxa_ocupacao <= 1.0
