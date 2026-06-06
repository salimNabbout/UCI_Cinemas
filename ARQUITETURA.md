# Arquitetura — IA Agentica para HVAC de Salas de Cinema

Documento mestre (referência viva). Consolida a especificação e registra as
decisões de projeto desta implementação. A IA é **camada supervisória**; o **PLC
IDEC FT2J** mantém segurança, intertravamentos, tempos mínimos e comando final.

---

## 1. Visão geral

```
            ┌──────────────────────── Orquestrador (60 s) ────────────────────────┐
 PLC/medidores ─► Skill01 ─► Skill02 ─► Skill03 ─► Skill04 ─► Skill05 ─► Skill06 ─► PLC (tags AI_*)
 bilheteria       contexto  ocupação   predição    FDD       otimização supervisão
 histórico                                                              + explicação
            └─────────── validação de schema + endurecimento (defesa em profundidade) ┘
```

- **Não** é IA monolítica: cada Skill tem responsabilidade única, contrato JSON e validação.
- **Nenhuma** Skill isolada comanda o PLC. Só o Orquestrador escreve as tags `AI_*`.
- O PLC decide **aceitar ou rejeitar** a recomendação.

## 2. Sistema físico e estados

| Estado | C1 | C2 | Capacidade relativa (inicial) |
|--------|----|----|-------------------------------|
| S0 | off | off | 0 |
| S1 | on  | off | 1 |
| S2 | off | on  | 2 |
| S3 | on  | on  | 3 |

**C2 ≈ 2× C1.** Modelos, função custo, penalidades e limites de ciclagem tratam
C2 de forma mais rigorosa. Capacidades são aprendidas do histórico (próxima fase).

Fonte única da topologia: `common/config.py::ESTADO_PARA_RELES`.

## 3. Segurança industrial (camada IA)

A IA só escreve recomendações: `AI_ENABLE, AI_REC_STATE, AI_SP_OFFSET, AI_BANDA_C1,
AI_BANDA_C2, AI_C2_ENTRY_OFFSET, AI_CONFIDENCE, AI_REASON_CODE, AI_VALID_UNTIL_SEC,
AI_BLOCK_REASON, AI_DIAG_CODE, AI_HEALTH_SCORE`.

O **PLC rejeita** se: `AUTO=0`, `PERMISSAO_GERAL=0`, `ALARME_CRITICO=1`, sensores
principais inválidos, watchdog IA expirado, tempo mínimo não cumprido, comando fora
de faixa, ciclagem excessiva, diagnóstico elétrico crítico, confiança < mínimo,
recomendação vencida.

A **IA replica** essas checagens (Skill 06 + endurecimento no Orquestrador) para
nunca propor o que o PLC iria rejeitar — **defesa em profundidade**: a segurança
não depende de um único componente.

Tempos mínimos (config): C1 ligada ≥120 s / desligada ≥180 s; C2 ligada ≥180 s /
desligada ≥300 s.

## 4. Contratos entre Skills (resumo)

Todos em `common/schemas.py` (Pydantic v2). Detalhe por Skill em
`skills/<skill>/references/`.

| Skill | Entrada | Saída |
|-------|---------|-------|
| 01 Aquisição/Contexto | `LeituraBruta` | `ContextoOutput` (features, estado, qualidade, bloqueios) |
| 02 Ocupação | `OcupacaoInput` | `OcupacaoOutput` (N pessoas, taxa, fase, cargas) |
| 03 Predição | `PredicaoInput` | `PredicaoOutput` (previsões S0..S3 × 5/10/15/30/60 min) |
| 04 FDD | `FDDInput` | `FDDOutput` (diagnósticos, health, risco) |
| 05 Otimização | `OtimizacaoInput` | `OtimizacaoOutput` (estado recomendado, custos, ganho) |
| 06 Supervisão | `SupervisaoInput` | `SaidaFinal` (comando supervisório + explicação) |

## 5. Fluxo de decisão do Orquestrador

1. Lê dados. 2. Skill01 → se inválido, **bloqueio** (reason 601/607). 3. Checa
permissões/alarme. 4. Skill02. 5. Skill03 (simula S0..S3). 6. Skill04. 7. Skill05
(função custo). 8. Pré-checa tempos mínimos da transição. 9. Skill06 (bloqueios +
comando + explicação). 10. Revalida schema e **endurece** (hard-stops). 11. Escreve
no PLC. 12. Audita e atualiza dashboard.

Prioridades em conflito: **segurança > conforto > economia**; ganho pequeno ⇒
manter estado (anti-ciclagem); baixa confiança ⇒ manter controle base do PLC.

## 6. Função custo (Skill 05)

```
J(estado) = w_conforto·Erro + w_energia·Energia + w_overshoot·RiscoOver
          + w_ciclagem·PenCiclagem + w_manutencao·PenManut
          + w_saturacao·RiscoSat + w_ocupacao·PenOcupacao
```

Pesos iniciais (config): 0.35 / 0.20 / 0.15 / 0.10 / 0.10 / 0.07 / 0.03 —
configuráveis e calibráveis. Estados que energizam máquina com diagnóstico
elétrico crítico ⇒ custo ∞ (inviáveis). C2 recebe penalidade de ciclagem maior.

## 7. Matriz FDD (Skill 04)

**20 regras (F01–F20) implementadas** + camada de inferência combinada (F07+F08,
F05+F06, F01+F02+F20, F19+F20, F03, F14+F15, F18, F17 isolado). Janelas temporais
(F03/F04), contadores (F13/F14/F16) e baselines (F19/F20) já operam quando o histórico
e os baselines são fornecidos. Diagnósticos elétricos críticos marcam
`bloqueia_atuacao=True` e a máquina (C1/C2) afetada.

## 8. Reason codes

`common/reason_codes.py`: 1xx manter · 2xx S1 · 3xx S2 · 4xx S3 · 5xx reduzir ·
6xx bloqueios. Toda saída carrega `AI_REASON_CODE`; bloqueios também `AI_BLOCK_REASON`.

## 9. Machine Learning (próxima fase)

| Modelo | Saída | Técnica recomendada |
|--------|-------|---------------------|
| A Ocupação | N pessoas, taxa, conf. | regras + regressão + suavização/Kalman |
| B Predição térmica | TRet 5..60 min | LightGBM/XGBoost/RF, ARX/ARIMAX |
| C Predição energética | P_total, energia | gradient boosting |
| D Risco | overshoot/saturação | classificação calibrada |
| E Anomalia | score + tipo | Isolation Forest/PCA/z-score/autoencoder |

**Validação temporal obrigatória** (walk-forward; treino passado, teste futuro;
sem split aleatório; sem vazamento de dados futuros). Metas: MAE TRet 15 min
≤ 0,5 °C; MAPE potência ≤ 10 %; redução de ciclagem de C2 e de overshoot; economia
sem perda de conforto.

## 10. Baselines e historização

- **Baselines** por segmento (estado × TExt × UR × ocupação × fase): DeltaT, P_total,
  Indice_Efic, tempo_para_SP, partidas/h, prob. overshoot/saturação, health médio.
  Usados para detectar degradação e **evitar falso diagnóstico** em clima severo/alta ocupação.
- **Historização**: brutos 5–10 s; agregados 1 min (média/mín/máx/desvio/transições/
  energia/diagnósticos/ocupação/fase). Mínimo 30 dias; recomendado ≥ 90 dias.

## 11. Estado da implementação

| Componente | Estado |
|------------|--------|
| Orquestrador (ciclo, gates, endurecimento, auditoria) | ✅ |
| Skill 01 Aquisição/Contexto | ✅ completa + testes + validador |
| Skill 02 Ocupação | ✅ modelo híbrido (bilheteria+fase+térmica+EMA) |
| Skill 03 Predição | ✅ RC calibrável multi-horizonte + hook de ML |
| Skill 04 FDD | ✅ F01–F20 + inferência combinada |
| Skill 05 Otimização | ✅ função custo + 10 regras + bandas (pesos a calibrar) |
| Skill 06 Supervisão | ✅ modo seguro + comando + explicação |
| **Testes / validadores** | ✅ 43 testes · 6 validadores de contrato |
| ML treinado (A–E), baselines reais, dashboard, persistência | ⬜ próxima fase |
| Calibração com dados da instalação (capacidades, pesos, limiares) | ⬜ próxima fase |

## 12. Critérios de aceitação (rastreio)

Orquestrador ✅ · 6 Skills responsabilidade única ✅ · contratos JSON ✅ · matriz FDD
F01–F20 ✅ · ocupação (modelo híbrido) ✅ · predição multi-horizonte S0..S3 ✅ ·
simulação de estados ✅ · função custo + 10 regras ✅ · regras de aceitação PLC ✅ ·
reason codes ✅ · logs auditáveis ✅ · explicação textual ✅ · bloqueio por baixa
confiança/risco ✅ · historização ⬜ (módulo de baselines pronto; falta persistência) ·
treino/validação de ML ⬜ (hook pronto; falta treinar) · dashboard ⬜.
