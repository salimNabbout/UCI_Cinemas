"""
Reason codes padronizados para rastreabilidade de toda recomendação/bloqueio.

Toda saída final carrega um AI_REASON_CODE (e, em bloqueios, AI_BLOCK_REASON).
Faixas:
    1xx = manter estado
    2xx = recomendar S1
    3xx = recomendar S2
    4xx = recomendar S3
    5xx = reduzir capacidade
    6xx = bloqueios (modo seguro)
"""

from __future__ import annotations

from enum import IntEnum


class ReasonCode(IntEnum):
    # --- Manter estado ---
    MANTER_ESTABILIDADE = 100
    MANTER_BAIXO_GANHO = 101
    MANTER_BAIXA_CONFIANCA = 102

    # --- Recomendar S1 ---
    S1_CARGA_LEVE = 200
    S1_AJUSTE_FINO = 201
    S1_RISCO_OVERSHOOT_C2 = 202

    # --- Recomendar S2 ---
    S2_CARGA_MEDIA = 300
    S2_C1_INSUFICIENTE = 301
    S2_ALTA_OCUPACAO = 302
    S2_ALTA_UMIDADE = 303
    S2_PREVISAO_SATURACAO_S1 = 304

    # --- Recomendar S3 ---
    S3_RECUPERACAO_TERMICA = 400
    S3_PRE_SESSAO_ALTA_OCUPACAO = 401
    S3_ERRO_TERMICO_ALTO = 402
    S3_ALTA_CARGA_EXT_INT = 403

    # --- Reduzir capacidade ---
    REDUZIR_RISCO_OVERSHOOT = 500
    REDUZIR_CONFORTO_ATENDIDO = 501
    REDUZIR_ECONOMIA = 502

    # --- Bloqueios (modo seguro) ---
    BLOQUEIO_ALARME_CRITICO = 600
    BLOQUEIO_SENSOR_INVALIDO = 601
    BLOQUEIO_TEMPO_MINIMO = 602
    BLOQUEIO_DIAG_ELETRICO_CRITICO = 603
    BLOQUEIO_WATCHDOG_EXPIRADO = 604
    BLOQUEIO_BAIXA_CONFIANCA = 605
    BLOQUEIO_RECOMENDACAO_VENCIDA = 606
    # Extras de robustez (mesma família 6xx)
    BLOQUEIO_DADOS_INVALIDOS = 607
    BLOQUEIO_AUTO_DESLIGADO = 608
    BLOQUEIO_PERMISSAO_GERAL = 609
    BLOQUEIO_ERRO_INTERNO_SKILL = 610


DESCRICAO: dict[int, str] = {
    100: "Manter estado por estabilidade",
    101: "Manter estado por baixo ganho de troca",
    102: "Manter estado por baixa confiança da IA",
    200: "Recomendar S1 por carga leve",
    201: "Recomendar S1 para ajuste fino próximo ao setpoint",
    202: "Recomendar S1 por risco de overshoot em C2",
    300: "Recomendar S2 por carga média",
    301: "Recomendar S2 por C1 insuficiente",
    302: "Recomendar S2 por alta ocupação",
    303: "Recomendar S2 por alta umidade",
    304: "Recomendar S2 por previsão de saturação em S1",
    400: "Recomendar S3 por recuperação térmica",
    401: "Recomendar S3 por pré-sessão com alta ocupação prevista",
    402: "Recomendar S3 por erro térmico alto",
    403: "Recomendar S3 por alta carga externa e interna simultânea",
    500: "Reduzir capacidade por risco de overshoot",
    501: "Reduzir capacidade por conforto atendido",
    502: "Reduzir capacidade por economia energética",
    600: "Bloquear por alarme crítico",
    601: "Bloquear por sensor inválido",
    602: "Bloquear por tempo mínimo não cumprido",
    603: "Bloquear por diagnóstico elétrico crítico",
    604: "Bloquear por watchdog IA expirado",
    605: "Bloquear por baixa confiança",
    606: "Bloquear por recomendação vencida",
    607: "Bloquear por dados inválidos / sensores principais inválidos",
    608: "Bloquear por AUTO desligado",
    609: "Bloquear por permissão geral negada",
    610: "Bloquear por erro interno em Skill",
}


def descrever(codigo: int) -> str:
    """Texto humano para um reason code (com fallback)."""
    return DESCRICAO.get(int(codigo), f"Reason code desconhecido ({codigo})")
