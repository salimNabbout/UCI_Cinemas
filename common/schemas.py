"""
Contratos (schemas) compartilhados entre o Orquestrador e as Skills.

Cada Skill tem ENTRADA e SAÍDA padronizadas em JSON. Aqui modelamos esses
contratos com Pydantic v2, garantindo validação automática nas fronteiras entre
componentes — premissa da arquitetura modular, auditável e testável.

Convenção:
  *Input  -> entrada de uma Skill
  *Output -> saída de uma Skill (validada/serializável)
Os nomes de campos seguem a especificação (mistura PT/EN proposital, fiel ao spec).
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


# ===========================================================================
# Enums de domínio
# ===========================================================================
class EstadoOperacional(str, Enum):
    S0 = "S0"
    S1 = "S1"
    S2 = "S2"
    S3 = "S3"


class QualidadeDados(str, Enum):
    BOA = "boa"
    MEDIA = "media"
    RUIM = "ruim"


class FaseSessao(str, Enum):
    SALA_VAZIA = "sala_vazia"
    ENTRADA_PUBLICO = "entrada_publico"
    INICIO_SESSAO = "inicio_sessao"
    SESSAO_EM_ANDAMENTO = "sessao_em_andamento"
    SAIDA_PUBLICO = "saida_publico"
    LIMPEZA = "limpeza"
    MANUTENCAO = "manutencao"


# Codificação numérica de fase_sessao exigida pela especificação.
FASE_SESSAO_COD: Dict[FaseSessao, int] = {
    FaseSessao.SALA_VAZIA: 0,
    FaseSessao.ENTRADA_PUBLICO: 1,
    FaseSessao.INICIO_SESSAO: 2,
    FaseSessao.SESSAO_EM_ANDAMENTO: 3,
    FaseSessao.SAIDA_PUBLICO: 4,
    FaseSessao.LIMPEZA: 5,
    FaseSessao.MANUTENCAO: 6,
}


class FonteEstimativa(str, Enum):
    SENSOR_DIRETO = "sensor_direto"
    BILHETERIA = "bilheteria"
    AGENDA_SESSAO = "agenda_sessao"
    INFERENCIA_TERMICA = "inferencia_termica"
    ESTIMATIVA_HIBRIDA = "estimativa_hibrida"


class Severidade(str, Enum):
    INFORMATIVO = "informativo"
    BAIXO = "baixo"
    MEDIO = "medio"
    ALTO = "alto"
    CRITICO = "critico"


class NivelRisco(str, Enum):
    BAIXO = "baixo"
    MEDIO = "medio"
    ALTO = "alto"
    CRITICO = "critico"


class Acao(str, Enum):
    MANTER_ESTADO = "manter_estado"
    TROCAR_ESTADO = "trocar_estado"
    REDUZIR_CAPACIDADE = "reduzir_capacidade"
    AUMENTAR_CAPACIDADE = "aumentar_capacidade"
    AJUSTAR_BANDA = "ajustar_banda"
    AJUSTAR_SETPOINT = "ajustar_setpoint"
    BLOQUEAR_RECOMENDACAO = "bloquear_recomendacao"


# ===========================================================================
# SKILL 01 — Aquisição e Contexto
# ===========================================================================
class LeituraBruta(BaseModel):
    """Entrada da Skill 01: leitura instantânea do PLC + medidores."""
    model_config = ConfigDict(extra="allow")  # tolera campos adicionais do PLC

    timestamp: str
    sala_id: str

    # Térmicas / ambientais
    TRet: Optional[float] = None
    TIns: Optional[float] = None
    TExt: Optional[float] = None
    UR: Optional[float] = None
    SP: Optional[float] = None

    # Elétricas C1
    V1_C1: Optional[float] = None
    V2_C1: Optional[float] = None
    V3_C1: Optional[float] = None
    I1_C1: Optional[float] = None
    I2_C1: Optional[float] = None
    I3_C1: Optional[float] = None
    P_C1: Optional[float] = None
    Q_C1: Optional[float] = None
    S_C1: Optional[float] = None

    # Elétricas C2
    V1_C2: Optional[float] = None
    V2_C2: Optional[float] = None
    V3_C2: Optional[float] = None
    I1_C2: Optional[float] = None
    I2_C2: Optional[float] = None
    I3_C2: Optional[float] = None
    P_C2: Optional[float] = None
    Q_C2: Optional[float] = None
    S_C2: Optional[float] = None

    # Estados / permissões
    C1_ON: bool = False
    C2_ON: bool = False
    AUTO: bool = True
    PERMISSAO_GERAL: bool = True
    ALARME_CRITICO: bool = False

    # Opcionais úteis p/ taxas e ciclagem (se o PLC/historiador fornecer)
    amostra_anterior: Optional["LeituraBruta"] = None
    intervalo_anterior_s: Optional[float] = None
    partidas_C1_h: Optional[int] = None
    partidas_C2_h: Optional[int] = None
    tempo_estado_atual_s: Optional[float] = None
    tempo_C1_ligada_s: Optional[float] = None
    tempo_C2_ligada_s: Optional[float] = None
    tempo_C1_desligada_s: Optional[float] = None
    tempo_C2_desligada_s: Optional[float] = None
    transicoes_estado_h: Optional[int] = None


class Features(BaseModel):
    """Features primárias calculadas pela Skill 01 (subconjunto contratual)."""
    model_config = ConfigDict(extra="allow")  # permite features extras derivadas

    DeltaT: float = 0.0
    Erro_SP: float = 0.0
    Erro_abs_SP: float = 0.0
    P_total_kW: float = 0.0
    Q_total: float = 0.0
    S_total: float = 0.0
    FP_C1: Optional[float] = None
    FP_C2: Optional[float] = None
    FP_total: Optional[float] = None
    Vmed_C1: Optional[float] = None
    Vmed_C2: Optional[float] = None
    Imed_C1: Optional[float] = None
    Imed_C2: Optional[float] = None
    Desbal_V_C1: Optional[float] = None
    Desbal_I_C1: Optional[float] = None
    Desbal_V_C2: Optional[float] = None
    Desbal_I_C2: Optional[float] = None
    Indice_Efic: Optional[float] = None
    Taxa_TRet: float = 0.0
    Taxa_TIns: float = 0.0
    Taxa_UR: float = 0.0
    Lift_Ext_Ret: Optional[float] = None


class ContextoOutput(BaseModel):
    """Saída da Skill 01."""
    sala_id: str
    timestamp: str
    dados_validos: bool
    sensores_invalidos: List[str] = Field(default_factory=list)
    qualidade_dados: QualidadeDados = QualidadeDados.RUIM
    estado_atual: EstadoOperacional = EstadoOperacional.S0
    features: Features = Field(default_factory=Features)
    bloqueios: List[str] = Field(default_factory=list)


# ===========================================================================
# SKILL 02 — Ocupação / População da Sala
# ===========================================================================
class CargaOcupacao(BaseModel):
    carga_sensivel_relativa: float = 0.0
    carga_latente_relativa: float = 0.0
    impacto_previsto_UR: float = 0.0


class OcupacaoOutput(BaseModel):
    """Saída da Skill 02."""
    N_pessoas_estimado: int = 0
    taxa_ocupacao: float = 0.0
    fase_sessao: FaseSessao = FaseSessao.SALA_VAZIA
    confianca_ocupacao: float = 0.0
    fonte_estimativa: FonteEstimativa = FonteEstimativa.AGENDA_SESSAO
    carga_ocupacao: CargaOcupacao = Field(default_factory=CargaOcupacao)


# ===========================================================================
# SKILL 03 — Predição Térmica-Energética
# ===========================================================================
class PrevisaoEstado(BaseModel):
    """Previsão multi-horizonte para um estado candidato."""
    model_config = ConfigDict(extra="allow")

    TRet_5min: float = 0.0
    TRet_10min: float = 0.0
    TRet_15min: float = 0.0
    TRet_30min: float = 0.0
    TRet_60min: float = 0.0
    P_total_15min_kW: float = 0.0
    energia_30min_kWh: float = 0.0
    DeltaT_15min: float = 0.0
    tempo_para_SP_min: float = 0.0
    risco_overshoot: float = Field(0.0, ge=0.0, le=1.0)
    risco_saturacao: float = Field(0.0, ge=0.0, le=1.0)
    acionavel: bool = True  # falso se o estado for fisicamente bloqueado pelo PLC


class PredicaoOutput(BaseModel):
    """Saída da Skill 03."""
    previsoes_por_estado: Dict[str, PrevisaoEstado] = Field(default_factory=dict)
    confianca_modelo: float = Field(0.0, ge=0.0, le=1.0)
    limites_modelo: List[str] = Field(default_factory=list)
    alertas_predicao: List[str] = Field(default_factory=list)


# ===========================================================================
# SKILL 04 — FDD / Diagnóstico / Manutenção
# ===========================================================================
class Diagnostico(BaseModel):
    codigo: str
    descricao: str
    severidade: Severidade = Severidade.INFORMATIVO
    confianca: float = Field(0.0, ge=0.0, le=1.0)
    evidencias: List[str] = Field(default_factory=list)
    diagnostico_provavel: str = ""
    acao_recomendada: str = ""
    bloqueia_atuacao: bool = False


class FDDOutput(BaseModel):
    """Saída da Skill 04."""
    diagnosticos: List[Diagnostico] = Field(default_factory=list)
    inferencias: List[str] = Field(default_factory=list)  # diagnósticos fortes combinados
    health_score: int = Field(100, ge=0, le=100)
    diagnostico_principal: str = ""
    risco_manutencao: NivelRisco = NivelRisco.BAIXO


# ===========================================================================
# SKILL 05 — Otimização de Controle
# ===========================================================================
class OtimizacaoOutput(BaseModel):
    """Saída da Skill 05."""
    estado_recomendado: EstadoOperacional = EstadoOperacional.S0
    acao: Acao = Acao.MANTER_ESTADO
    custos: Dict[str, float] = Field(default_factory=dict)
    ganho_estimado: float = 0.0
    motivos: List[str] = Field(default_factory=list)
    riscos: List[str] = Field(default_factory=list)
    confianca_otimizacao: float = Field(0.0, ge=0.0, le=1.0)
    # Refinos de controle (recomendações supervisórias finas)
    reason_code_sugerido: Optional[int] = None
    banda_C1: float = 0.0          # largura de banda/histerese recomendada p/ C1 (°C)
    banda_C2: float = 0.0          # idem C2 (maior, anti-ciclagem)
    c2_entry_offset: float = 0.0   # °C acima do SP para liberar entrada de C2
    sp_offset: float = 0.0         # offset de setpoint (ex.: pré-resfriamento)


# ===========================================================================
# SKILL 06 — Supervisão Final e Explicação (saída final ao PLC)
# ===========================================================================
class ComandoSupervisorio(BaseModel):
    """
    ÚNICO payload que vai ao PLC. São RECOMENDAÇÕES; o PLC decide aceitar/rejeitar.
    A IA jamais escreve bobinas/contatores/saídas finais.
    """
    AI_ENABLE: bool = False
    AI_REC_STATE: int = 0          # 0..3 mapeando S0..S3
    AI_SP_OFFSET: float = 0.0
    AI_BANDA_C1: float = 0.0
    AI_BANDA_C2: float = 0.0
    AI_C2_ENTRY_OFFSET: float = 0.0
    AI_CONFIDENCE: float = Field(0.0, ge=0.0, le=1.0)
    AI_REASON_CODE: int = 0
    AI_VALID_UNTIL_SEC: int = 0
    AI_BLOCK_REASON: int = 0
    AI_DIAG_CODE: int = 0
    AI_HEALTH_SCORE: int = Field(100, ge=0, le=100)
    AI_HEARTBEAT: int = 0   # contador de vida (watchdog do PLC); incrementa a cada ciclo


class PrevisoesResumo(BaseModel):
    model_config = ConfigDict(extra="allow")
    TRet_5min: float = 0.0
    TRet_10min: float = 0.0
    TRet_15min: float = 0.0
    TRet_30min: float = 0.0
    P_total_15min_kW: float = 0.0
    energia_30min_kWh: float = 0.0
    tempo_para_SP_min: float = 0.0
    risco_overshoot: float = 0.0
    risco_saturacao: float = 0.0


class OcupacaoResumo(BaseModel):
    N_pessoas_estimado: int = 0
    taxa_ocupacao: float = 0.0
    confianca_ocupacao: float = 0.0
    fonte_estimativa: FonteEstimativa = FonteEstimativa.AGENDA_SESSAO


class EficienciaResumo(BaseModel):
    DeltaT: float = 0.0
    P_total_kW: float = 0.0
    Indice_Efic: float = 0.0
    Indice_Efic_vs_historico_pct: float = 0.0


class RestricoesResumo(BaseModel):
    tempo_minimo_ok: bool = True
    sem_alarme_critico: bool = True
    sensores_validos: bool = True
    watchdog_ok: bool = True
    motivos_bloqueio: List[str] = Field(default_factory=list)


class SaidaFinal(BaseModel):
    """Contrato final emitido pela Skill 06 / Orquestrador."""
    timestamp: str
    sala_id: str
    estado_atual: EstadoOperacional
    estado_recomendado: EstadoOperacional
    acao: Acao
    pode_atuar: bool
    confianca: float = Field(0.0, ge=0.0, le=1.0)
    horizonte_decisao_min: int = 15
    previsoes: PrevisoesResumo = Field(default_factory=PrevisoesResumo)
    ocupacao: OcupacaoResumo = Field(default_factory=OcupacaoResumo)
    eficiencia: EficienciaResumo = Field(default_factory=EficienciaResumo)
    diagnosticos: List[Diagnostico] = Field(default_factory=list)
    restricoes: RestricoesResumo = Field(default_factory=RestricoesResumo)
    comando_supervisorio: ComandoSupervisorio = Field(default_factory=ComandoSupervisorio)
    explicacao: str = ""


# Resolve a auto-referência de LeituraBruta.amostra_anterior
LeituraBruta.model_rebuild()
