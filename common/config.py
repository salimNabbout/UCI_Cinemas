"""
Configuração central do sistema HVAC agentico.

Todos os parâmetros operacionais (faixas físicas, tempos mínimos, capacidades,
pesos da função custo, limiares FDD, mínimos de confiança) ficam aqui para serem
**parametrizáveis e calibráveis** por sala/condição, conforme exige a especificação.

Nada neste arquivo comanda saídas físicas: são apenas parâmetros da camada de IA.
Os tempos mínimos aqui replicam os do PLC apenas para que a IA NÃO recomende algo
que o PLC iria rejeitar; a autoridade final continua sendo do PLC.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Tuple


# ---------------------------------------------------------------------------
# Faixas físicas plausíveis (validação de sensores na Skill 01)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FaixasFisicas:
    TRet: Tuple[float, float] = (10.0, 45.0)   # °C
    TIns: Tuple[float, float] = (5.0, 35.0)    # °C
    TExt: Tuple[float, float] = (0.0, 50.0)    # °C
    UR: Tuple[float, float] = (10.0, 100.0)    # %
    SP: Tuple[float, float] = (16.0, 30.0)     # °C (faixa de setpoint admissível)
    # Elétricas — limites grosseiros de plausibilidade (rede trifásica ~220/380 V)
    tensao: Tuple[float, float] = (150.0, 480.0)   # V por fase
    corrente: Tuple[float, float] = (0.0, 200.0)   # A por fase


# ---------------------------------------------------------------------------
# Capacidades térmicas relativas por estado (valores INICIAIS; aprender do histórico)
# ---------------------------------------------------------------------------
CAPACIDADE_RELATIVA: Dict[str, float] = {
    "S0": 0.0,
    "S1": 1.0,   # C1
    "S2": 2.0,   # C2 ≈ 2× C1
    "S3": 3.0,   # C1 + C2
}

# Mapeamento estado -> (C1_ON, C2_ON) — fonte única de verdade da topologia
ESTADO_PARA_RELES: Dict[str, Tuple[bool, bool]] = {
    "S0": (False, False),
    "S1": (True, False),
    "S2": (False, True),
    "S3": (True, True),
}
RELES_PARA_ESTADO: Dict[Tuple[bool, bool], str] = {
    v: k for k, v in ESTADO_PARA_RELES.items()
}


# ---------------------------------------------------------------------------
# Tempos mínimos (segundos) — proteção anti-ciclagem. C2 mais rigorosa que C1.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TemposMinimos:
    C1_ligada_min_s: int = 120
    C1_desligada_min_s: int = 180
    C2_ligada_min_s: int = 180
    C2_desligada_min_s: int = 300


# ---------------------------------------------------------------------------
# Limites de ciclagem (partidas por hora) — C2 mais restritiva.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LimitesCiclagem:
    partidas_C1_h_max: int = 6
    partidas_C2_h_max: int = 4
    transicoes_estado_h_max: int = 10


# ---------------------------------------------------------------------------
# Pesos da função custo (Skill 05) — somam ~1.0; configuráveis/calibráveis.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PesosCusto:
    conforto: float = 0.35
    energia: float = 0.20
    overshoot: float = 0.15
    ciclagem: float = 0.10
    manutencao: float = 0.10
    saturacao: float = 0.07
    ocupacao: float = 0.03


# ---------------------------------------------------------------------------
# Limiares de conforto / decisão
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LimiaresConforto:
    banda_conforto_C: float = 0.5        # +/- em torno do SP considerado "conforto"
    limite_overshoot_C: float = 0.8      # TRet < SP - 0.8 => overshoot
    limite_saturacao_C: float = 1.0      # TRet > SP + 1.0 (persistente) => saturação
    horizonte_decisao_min: int = 15      # horizonte usado para o erro/energia da decisão
    ganho_minimo_troca: float = 0.05     # ganho relativo de custo p/ justificar troca de estado
    risco_alto: float = 0.60             # limiar p/ overrides de overshoot/saturação
    erro_termico_alto_C: float = 2.0     # |Erro_SP| que caracteriza erro térmico alto
    erro_ajuste_fino_C: float = 0.8      # |Erro_SP| em que C1 faz ajuste fino


# ---------------------------------------------------------------------------
# Bandas de controle recomendadas (histerese / entrada de C2)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class BandasControle:
    banda_C1_default: float = 0.5        # °C de histerese para C1 (ajuste fino)
    banda_C2_default: float = 1.0        # °C de histerese para C2 (maior, anti-ciclagem)
    c2_entry_offset_default: float = 1.5 # °C acima do SP p/ liberar entrada de C2
    sp_offset_pre_sessao: float = -1.0   # pré-resfriamento antes de alta ocupação


# ---------------------------------------------------------------------------
# Mínimos de confiança — abaixo disso, manter controle base do PLC / bloquear.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MinimosConfianca:
    geral: float = 0.50          # confiança consolidada mínima p/ atuar
    predicao: float = 0.45       # confiança mínima do modelo de predição
    ocupacao: float = 0.40       # confiança mínima da estimativa de ocupação
    otimizacao: float = 0.50     # confiança mínima da otimização


# ---------------------------------------------------------------------------
# Limiares da matriz FDD (Skill 04) — parametrizáveis por sala.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LimiaresFDD:
    deltaT_baixo_C: float = 5.0          # F01
    erro_sp_significativo_C: float = 1.0
    p_total_alto_frac: float = 0.80      # F02: fração de P_nominal_total
    deltaT_baixo_consumo_C: float = 4.0  # F02
    deltaT_alto_C: float = 11.0          # F03 (suspeita de baixa vazão)
    queda_TRet_min_C_15min: float = 0.5  # F03
    deltaT_instavel_C: float = 4.0       # F04 (amplitude em 10 min)
    desbal_V_pct: float = 2.0            # F05/F07
    desbal_I_pct: float = 5.0            # F06/F08
    corrente_alta_frac: float = 1.10     # F09/F10 (110% de I_nom)
    tempo_min_ligado_diag_s: int = 600   # F01/F02: > 10 min ligado
    overshoot_persistencia_s: int = 120  # F15
    carga_ext_TExt_C: float = 34.0       # F17
    carga_ext_UR_pct: float = 65.0       # F17
    ocupacao_alta_frac: float = 0.70     # F18
    efic_degradada_frac: float = 0.85    # F19 (< 85% da média histórica)
    tempo_resposta_degradado_frac: float = 1.25  # F20 (> 125% do esperado)


# ---------------------------------------------------------------------------
# Dados nominais por máquina (placa / projeto) — usados por FDD e energia.
# Valores de exemplo; ajustar à instalação real.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DadosNominais:
    I_nom_C1: float = 20.0     # A
    I_nom_C2: float = 38.0     # A (≈ 2× C1)
    P_nom_C1_kW: float = 7.0
    P_nom_C2_kW: float = 14.0  # ≈ 2× C1
    FP_min_C1: float = 0.80
    FP_min_C2: float = 0.80

    @property
    def P_nominal_total_kW(self) -> float:
        return self.P_nom_C1_kW + self.P_nom_C2_kW


# ---------------------------------------------------------------------------
# Parâmetros do modelo térmico de 1ª ordem (RC) — calibráveis por sala.
# TRet_{t+1} = TRet_t + dt*(k_ext*(TExt-TRet) + q_pessoas*n_norm
#              + q_ur*ur_norm - cooling_por_capacidade*Capacidade(estado))
# Valores iniciais conservadores; substituir por ajuste a dados reais ou por ML.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ParametrosTermicos:
    k_ext: float = 0.010            # acoplamento térmico com o ambiente (1/min)
    q_pessoas: float = 0.020        # °C/min por ocupação normalizada (0..1)
    q_ur: float = 0.004             # °C/min por UR normalizada
    cooling_por_capacidade: float = 0.060  # °C/min por unidade de capacidade relativa
    k_sigmoide_risco: float = 1.5   # inclinação da sigmoide de risco
    confianca_base: float = 0.60    # confiança do modelo físico não calibrado


# ---------------------------------------------------------------------------
# Watchdog / validade de recomendação
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Temporizacao:
    ciclo_orquestrador_s: int = 60
    validade_recomendacao_s: int = 300     # AI_VALID_UNTIL_SEC default
    watchdog_ia_timeout_s: int = 180       # PLC ignora IA se não atualizar nesse tempo


# ---------------------------------------------------------------------------
# Configuração agregada
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Config:
    sala_id: str = "SALA_DEFAULT"
    faixas: FaixasFisicas = field(default_factory=FaixasFisicas)
    tempos_minimos: TemposMinimos = field(default_factory=TemposMinimos)
    ciclagem: LimitesCiclagem = field(default_factory=LimitesCiclagem)
    pesos: PesosCusto = field(default_factory=PesosCusto)
    conforto: LimiaresConforto = field(default_factory=LimiaresConforto)
    bandas: BandasControle = field(default_factory=BandasControle)
    confianca: MinimosConfianca = field(default_factory=MinimosConfianca)
    fdd: LimiaresFDD = field(default_factory=LimiaresFDD)
    nominais: DadosNominais = field(default_factory=DadosNominais)
    termico: ParametrosTermicos = field(default_factory=ParametrosTermicos)
    temporizacao: Temporizacao = field(default_factory=Temporizacao)
    fator_comparecimento_inicial: float = 0.85


# Instância padrão pronta para uso/import.
CONFIG_PADRAO = Config()
