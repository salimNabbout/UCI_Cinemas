"""
Skill 02 — Ocupação / População da Sala  (cinema-occupancy-estimator-skill)

IMPLEMENTAÇÃO COMPLETA (modelo híbrido):
  prior de bilheteria (ingressos × fator_comparecimento calibrável)
  → curva de fase da sessão (entrada/sessão/saída)
  → correção por inferência térmica (Taxa_TRet / Taxa_UR)
  → suavização temporal (EMA) com a estimativa anterior.

A ocupação é tratada como variável CRÍTICA de carga térmica (sensível + latente),
pois altera tempo de resposta e umidade. Pessoas geram ~⅓ de carga latente.

Hierarquia de fonte: medição direta > bilheteria > agenda; a inferência térmica
ajusta a estimativa e eleva a confiança quando concorda com o prior.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from common.config import Config, CONFIG_PADRAO
from common.schemas import (
    CargaOcupacao,
    FaseSessao,
    FonteEstimativa,
    OcupacaoOutput,
)
from common.skill_base import Skill

# Multiplicadores de fator de comparecimento (calibráveis).
_FATOR_DIA = {"sexta": 1.05, "sabado": 1.08, "domingo": 1.06,
              "segunda": 0.95, "terca": 0.93, "quarta": 0.95, "quinta": 0.97}
_FATOR_TIPO = {"estreia": 1.12, "evento": 1.10, "infantil": 1.0,
               "normal": 1.0, "outro": 1.0}
# Fração da plateia presente por fase (curva de presença).
_PRESENCA_FASE = {
    FaseSessao.SALA_VAZIA: 0.0,
    FaseSessao.ENTRADA_PUBLICO: 0.5,
    FaseSessao.INICIO_SESSAO: 0.9,
    FaseSessao.SESSAO_EM_ANDAMENTO: 1.0,
    FaseSessao.SAIDA_PUBLICO: 0.3,
    FaseSessao.LIMPEZA: 0.0,
    FaseSessao.MANUTENCAO: 0.0,
}


def _parse_hhmm(s: Optional[str]) -> Optional[int]:
    """'HH:MM' -> minutos desde 00:00."""
    if not s:
        return None
    try:
        h, m = s.split(":")[:2]
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


class OcupacaoInput(BaseModel):
    sala_id: str
    timestamp: str
    capacidade_sala: int = 0
    ingressos_vendidos: int = 0
    N_pessoas_medido: Optional[int] = None
    horario_inicio_sessao: Optional[str] = None
    horario_fim_sessao: Optional[str] = None
    horario_atual: Optional[str] = None
    dia_semana: Optional[str] = None
    tipo_sessao: str = "normal"
    fase_sessao: Optional[FaseSessao] = None  # se None, é inferida pela agenda
    TRet: Optional[float] = None
    UR: Optional[float] = None
    Taxa_TRet: float = 0.0
    Taxa_UR: float = 0.0
    historico_comparecimento: List[float] = Field(default_factory=list)
    # Estado temporal (suavização)
    N_pessoas_anterior: Optional[int] = None
    alpha_suavizacao: float = 0.4
    minutos_pre_entrada: int = 20
    minutos_pos_saida: int = 15


class OccupancySkill(Skill[OcupacaoInput, OcupacaoOutput]):
    nome = "cinema-occupancy-estimator-skill"
    versao = "1.0.0"

    def __init__(self, config: Config = CONFIG_PADRAO):
        self.cfg = config

    # ----------------------------------------------------------------- #
    def _inferir_fase(self, x: OcupacaoInput) -> FaseSessao:
        if x.fase_sessao is not None:
            return x.fase_sessao
        agora = _parse_hhmm(x.horario_atual)
        inicio = _parse_hhmm(x.horario_inicio_sessao)
        fim = _parse_hhmm(x.horario_fim_sessao)
        if agora is None or inicio is None:
            return FaseSessao.SALA_VAZIA
        if agora < inicio - x.minutos_pre_entrada:
            return FaseSessao.SALA_VAZIA
        if agora < inicio:
            return FaseSessao.ENTRADA_PUBLICO
        if agora < inicio + 5:
            return FaseSessao.INICIO_SESSAO
        if fim is not None:
            if agora <= fim:
                return FaseSessao.SESSAO_EM_ANDAMENTO
            if agora <= fim + x.minutos_pos_saida:
                return FaseSessao.SAIDA_PUBLICO
            return FaseSessao.LIMPEZA
        return FaseSessao.SESSAO_EM_ANDAMENTO

    def _fator_comparecimento(self, x: OcupacaoInput) -> float:
        f = self.cfg.fator_comparecimento_inicial
        if x.historico_comparecimento:
            # Média histórica tem prioridade como prior calibrado.
            f = sum(x.historico_comparecimento) / len(x.historico_comparecimento)
        f *= _FATOR_DIA.get((x.dia_semana or "").lower(), 1.0)
        f *= _FATOR_TIPO.get((x.tipo_sessao or "normal").lower(), 1.0)
        return max(0.0, min(f, 1.0))

    def _correcao_termica(self, x: OcupacaoInput, fonte: FonteEstimativa) -> float:
        """Fator multiplicativo de correção pela resposta térmica observada."""
        if fonte == FonteEstimativa.SENSOR_DIRETO:
            return 1.0  # medição direta não precisa de correção
        # Pessoas aquecem e umidificam: TRet e UR subindo juntos => mais gente.
        if x.Taxa_TRet > 0.1 and x.Taxa_UR > 0.1:
            return 1.10
        if x.Taxa_TRet < -0.05 and x.Taxa_UR < 0.0:
            return 0.90
        return 1.0

    # ----------------------------------------------------------------- #
    def run(self, entrada: OcupacaoInput) -> OcupacaoOutput:
        cap = max(entrada.capacidade_sala, 0)
        fase = self._inferir_fase(entrada)
        presenca = _PRESENCA_FASE[fase]

        # 1) Prior por fonte.
        if entrada.N_pessoas_medido is not None:
            n_prior = float(entrada.N_pessoas_medido)
            fonte = FonteEstimativa.SENSOR_DIRETO
            conf_fonte = 0.9
        elif entrada.ingressos_vendidos > 0:
            fator = self._fator_comparecimento(entrada)
            n_prior = entrada.ingressos_vendidos * fator * presenca
            fonte = FonteEstimativa.BILHETERIA
            conf_fonte = 0.6
        else:
            n_prior = cap * presenca * 0.3 if cap else 0.0
            fonte = FonteEstimativa.AGENDA_SESSAO
            conf_fonte = 0.3

        # 2) Correção térmica.
        correcao = self._correcao_termica(entrada, fonte)
        n_corrigido = n_prior * correcao
        if correcao != 1.0 and fonte != FonteEstimativa.SENSOR_DIRETO:
            fonte = FonteEstimativa.ESTIMATIVA_HIBRIDA

        # 3) Suavização temporal (EMA) com estimativa anterior.
        if entrada.N_pessoas_anterior is not None:
            a = entrada.alpha_suavizacao
            n_suave = a * n_corrigido + (1 - a) * entrada.N_pessoas_anterior
        else:
            n_suave = n_corrigido

        # 4) Limites físicos.
        if cap > 0:
            n_suave = min(n_suave, cap)
        n_int = int(round(max(n_suave, 0.0)))
        taxa = (n_int / cap) if cap > 0 else 0.0

        # 5) Confiança: fonte + bônus por concordância térmica + histórico.
        confianca = conf_fonte
        if correcao == 1.0 and fonte in (FonteEstimativa.BILHETERIA,
                                         FonteEstimativa.ESTIMATIVA_HIBRIDA):
            confianca += 0.1  # térmica não contradiz o prior
        if entrada.historico_comparecimento:
            confianca += 0.05
        confianca = round(min(confianca, 0.95), 3)

        # 6) Cargas térmicas relativas (sensível ~ pessoas; latente cresce com UR).
        ur_fator = 1.0
        if entrada.UR is not None:
            ur_fator = 1.0 + max(0.0, (entrada.UR - 50.0) / 100.0)
        carga = CargaOcupacao(
            carga_sensivel_relativa=round(taxa, 3),
            carga_latente_relativa=round(min(taxa * 0.5 * ur_fator, 1.0), 3),
            impacto_previsto_UR=round(taxa * 6.0, 2),  # pp de UR estimados
        )

        return OcupacaoOutput(
            N_pessoas_estimado=n_int,
            taxa_ocupacao=round(taxa, 3),
            fase_sessao=fase,
            confianca_ocupacao=confianca,
            fonte_estimativa=fonte,
            carga_ocupacao=carga,
        )
