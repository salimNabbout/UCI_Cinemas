"""Testes da Skill 01 — Aquisição e Contexto (padrão de referência)."""

from common.schemas import LeituraBruta, QualidadeDados, EstadoOperacional
from skills.skill01_data_context import DataContextSkill


def _leitura_ok(**over) -> LeituraBruta:
    base = dict(
        timestamp="2026-06-06 20:15:00", sala_id="SALA_03",
        TRet=26.0, TIns=14.0, TExt=31.0, UR=58.0, SP=24.0,
        V1_C1=220, V2_C1=219, V3_C1=221, I1_C1=12.0, I2_C1=12.2, I3_C1=11.8,
        P_C1=7.0, Q_C1=2.0, S_C1=7.3, P_C2=0.0, Q_C2=0.0, S_C2=0.0,
        C1_ON=True, C2_ON=False, AUTO=True, PERMISSAO_GERAL=True, ALARME_CRITICO=False,
    )
    base.update(over)
    return LeituraBruta(**base)


def test_features_basicas():
    out = DataContextSkill().run(_leitura_ok())
    assert out.dados_validos is True
    assert out.estado_atual == EstadoOperacional.S1
    assert abs(out.features.DeltaT - 12.0) < 1e-6      # 26 - 14
    assert abs(out.features.Erro_SP - 2.0) < 1e-6      # 26 - 24
    assert abs(out.features.Erro_abs_SP - 2.0) < 1e-6
    assert abs(out.features.P_total_kW - 7.0) < 1e-6
    assert out.features.Indice_Efic is not None


def test_erro_abs_sempre_positivo():
    out = DataContextSkill().run(_leitura_ok(TRet=23.0, SP=24.0))  # Erro_SP negativo
    assert out.features.Erro_SP < 0
    assert out.features.Erro_abs_SP == abs(out.features.Erro_SP)


def test_sensor_principal_invalido_bloqueia():
    out = DataContextSkill().run(_leitura_ok(TRet=999.0))
    assert out.dados_validos is False
    assert "TRet" in out.sensores_invalidos
    assert out.qualidade_dados == QualidadeDados.RUIM
    assert len(out.bloqueios) >= 1


def test_estado_por_reles():
    assert DataContextSkill().run(_leitura_ok(C1_ON=False, C2_ON=False)).estado_atual == EstadoOperacional.S0
    assert DataContextSkill().run(_leitura_ok(C1_ON=False, C2_ON=True)).estado_atual == EstadoOperacional.S2
    assert DataContextSkill().run(_leitura_ok(C1_ON=True, C2_ON=True)).estado_atual == EstadoOperacional.S3


def test_taxa_com_amostra_anterior():
    ant = _leitura_ok(TRet=27.0)
    out = DataContextSkill().run(_leitura_ok(TRet=26.0, amostra_anterior=ant, intervalo_anterior_s=60))
    # caiu 1 °C em 1 min -> -1.0 °C/min
    assert abs(out.features.Taxa_TRet - (-1.0)) < 1e-6


def test_desbalanceamento_corrente():
    out = DataContextSkill().run(_leitura_ok(I1_C1=20, I2_C1=10, I3_C1=12))
    assert out.features.Desbal_I_C1 is not None
    assert out.features.Desbal_I_C1 > 0
