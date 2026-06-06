# Skill 04 — Matriz FDD (regras de domínio)

Limiares parametrizáveis em `common/config.py::LimiaresFDD`. Nominais por máquina em
`DadosNominais` (C2 ≈ 2× C1).

| Código | Nome | Condição (resumo) | Severidade | Bloqueia |
|--------|------|-------------------|------------|:--------:|
| F01 | Baixa capacidade térmica | ligado >10 min · DeltaT<5 · \|Erro_SP\|>1 | alto | — |
| F02 | Consumo alto sem resposta | P_total>80%·P_nom · DeltaT<4 · \|Erro_SP\|>1 | alto | — |
| F03 | Baixa vazão de ar | DeltaT>11 · \|Erro_SP\|>1 · TRet não cai ≥0,5 °C/15 min | alto | — |
| F04 | DeltaT instável | amplitude DeltaT (10 min) > 4 | médio | — |
| F05 | Desbal. tensão C1 | C1_ON · Desbal_V_C1>2% | alto | ✅ |
| F06 | Desbal. corrente C1 | C1_ON · Desbal_I_C1>5% | alto | ✅ |
| F07 | Desbal. tensão C2 | C2_ON · Desbal_V_C2>2% | alto | ✅ |
| F08 | Desbal. corrente C2 | C2_ON · Desbal_I_C2>5% | alto | ✅ |
| F09 | Corrente alta C1 | C1_ON · Imed_C1>110%·I_nom | crítico | ✅ |
| F10 | Corrente alta C2 | C2_ON · Imed_C2>110%·I_nom | crítico | ✅ |
| F11 | FP anormal C1 | C1_ON · FP_C1<FP_min | médio | — |
| F12 | FP anormal C2 | C2_ON · FP_C2<FP_min | médio | — |
| F13 | Ciclagem excessiva C1 | partidas_C1_h>6 | médio | — |
| F14 | Ciclagem excessiva C2 | partidas_C2_h>4 | alto | — |
| F15 | Overshoot térmico | Erro_SP < −0,8 (persistente) | médio | — |
| F16 | Troca excessiva de estado | transições_estado_h > limite | médio | — |
| F17 | Alta carga ambiental | TExt>34 · UR>65 · \|Erro_SP\|>1,5 · P alto | informativo | — |
| F18 | Carga por ocupação | taxa_ocup>70% · UR↑ · TRet↑ · P alto | informativo | — |
| F19 | Eficiência degradada | Indice_Efic_dia < 85% do baseline | alto | — |
| F20 | Tempo de resposta degradado | tempo_para_SP > 125% do baseline | médio | — |

## Inferência combinada
- **F07+F08** → problema elétrico C2 (forte) · **F05+F06** → elétrico C1 (forte)
- **F01+F02+F20** → degradação térmica/baixa capacidade (forte)
- **F19+F20** → degradação progressiva (forte) · **F03** → baixa vazão (forte)
- **F14+F15** → C2 agressiva/capacidade excessiva perto do SP
- **F18** → carga interna por ocupação (contexto)
- **F17 isolado** (sem outra falha) → alta carga ambiental — **não** classificar como falha

## Anti-falso-positivo
Consumo alto **não** é falha sem analisar TExt, UR, ocupação e fase. F17/F18 são
informativos e contextualizam o consumo; só viram preocupação combinados a falhas reais.

## Janelas e baselines
- F03 usa `historico.TRet` (15 min); F04 usa `historico.DeltaT` (10 min).
- F19/F20 usam `baselines.buscar(estado, TExt, UR, taxa_ocup, fase)` com fallback
  progressivo (relaxa fase → ocupação → estado). Sem baseline ⇒ regra não avaliada.
