"""Testes do Orquestrador: fluxo completo, bloqueios e segurança."""

from common.reason_codes import ReasonCode
from common.schemas import Acao, EstadoOperacional, FaseSessao, LeituraBruta
from orchestrator import Orquestrador
from orchestrator.plc_interface import MockPLC
from skills.skill02_occupancy import OcupacaoInput


def _leitura(**over) -> LeituraBruta:
    base = dict(
        timestamp="2026-06-06 20:15:00", sala_id="SALA_03",
        TRet=26.8, TIns=14.2, TExt=33.0, UR=60.0, SP=24.0,
        V1_C1=220, V2_C1=220, V3_C1=220, I1_C1=12, I2_C1=12, I3_C1=12,
        P_C1=7.0, Q_C1=2.0, S_C1=7.3, P_C2=0.0, Q_C2=0.0, S_C2=0.0,
        C1_ON=True, C2_ON=False, AUTO=True, PERMISSAO_GERAL=True, ALARME_CRITICO=False,
        tempo_C1_ligada_s=900, tempo_C2_desligada_s=1200,
    )
    base.update(over)
    return LeituraBruta(**base)


def _ocup() -> OcupacaoInput:
    return OcupacaoInput(
        sala_id="SALA_03", timestamp="2026-06-06 20:15:00",
        capacidade_sala=180, ingressos_vendidos=150,
        fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO,
        TRet=26.8, UR=60.0,
    )


def test_ciclo_normal_emite_saida_valida():
    leitura = _leitura()
    plc = MockPLC(leitura)
    saida = Orquestrador(plc=plc).executar_ciclo(leitura, ocupacao_input=_ocup())
    assert saida.sala_id == "SALA_03"
    assert saida.estado_atual == EstadoOperacional.S1
    # PLC recebeu exatamente o bloco AI_*
    assert plc.ultimo_comando is not None
    assert plc.ultimo_comando["AI_REASON_CODE"] != 0
    # confiança e validade coerentes com pode_atuar
    if saida.pode_atuar:
        assert saida.comando_supervisorio.AI_VALID_UNTIL_SEC > 0
    else:
        assert saida.comando_supervisorio.AI_VALID_UNTIL_SEC == 0


def test_dados_invalidos_bloqueia():
    saida = Orquestrador().executar_ciclo(_leitura(TRet=999.0), ocupacao_input=_ocup())
    assert saida.pode_atuar is False
    assert saida.acao == Acao.BLOQUEAR_RECOMENDACAO
    assert saida.comando_supervisorio.AI_ENABLE is False
    assert saida.comando_supervisorio.AI_BLOCK_REASON in (
        int(ReasonCode.BLOQUEIO_DADOS_INVALIDOS),
        int(ReasonCode.BLOQUEIO_SENSOR_INVALIDO),
    )


def test_alarme_critico_bloqueia():
    saida = Orquestrador().executar_ciclo(_leitura(ALARME_CRITICO=True), ocupacao_input=_ocup())
    assert saida.pode_atuar is False
    assert saida.comando_supervisorio.AI_BLOCK_REASON == int(ReasonCode.BLOQUEIO_ALARME_CRITICO)


def test_auto_desligado_bloqueia():
    saida = Orquestrador().executar_ciclo(_leitura(AUTO=False), ocupacao_input=_ocup())
    assert saida.pode_atuar is False
    assert saida.comando_supervisorio.AI_BLOCK_REASON == int(ReasonCode.BLOQUEIO_AUTO_DESLIGADO)


def test_eletrico_critico_c2_nao_recomenda_c2():
    # C2 ligada com sobrecorrente/desbalanceamento severo
    leitura = _leitura(
        C2_ON=True, V1_C2=220, V2_C2=205, V3_C2=221,
        I1_C2=60, I2_C2=20, I3_C2=42, P_C2=14.0, Q_C2=6.0, S_C2=16.0,
        tempo_C2_ligada_s=900,
    )
    saida = Orquestrador().executar_ciclo(leitura, ocupacao_input=_ocup())
    # Deve haver diagnóstico elétrico em C2 e a recomendação não pode habilitar C2
    codigos = {d.codigo for d in saida.diagnosticos}
    assert codigos & {"F07", "F08", "F10"}
    if saida.pode_atuar:
        # estado recomendado não pode ligar C2 (S2 ou S3)
        assert saida.estado_recomendado not in (EstadoOperacional.S2, EstadoOperacional.S3)


def test_saida_sempre_tem_reason_code():
    for over in ({}, {"TRet": 999.0}, {"ALARME_CRITICO": True}, {"AUTO": False}):
        saida = Orquestrador().executar_ciclo(_leitura(**over), ocupacao_input=_ocup())
        assert saida.comando_supervisorio.AI_REASON_CODE != 0


def test_heartbeat_incrementa_por_ciclo():
    orq = Orquestrador()
    hb = []
    for _ in range(3):
        s = orq.executar_ciclo(_leitura(), ocupacao_input=_ocup())
        hb.append(s.comando_supervisorio.AI_HEARTBEAT)
    assert hb == [1, 2, 3]
    # também incrementa em ciclos bloqueados
    s = orq.executar_ciclo(_leitura(TRet=999.0), ocupacao_input=_ocup())
    assert s.comando_supervisorio.AI_HEARTBEAT == 4
