# Skill 04 — FDD / Diagnóstico / Manutenção

**Nome técnico:** `hvac-fdd-maintenance-skill` · **Versão:** 1.0.0
**Responsabilidade única:** executar a matriz FDD (F01–F20), combinar evidências,
gerar hipóteses de falha (severidade, confiança, ação) e o `health_score`.

## 1. Quando usar
Após Skill 01/02/03, a cada ciclo. Não otimiza nem comanda — apenas diagnostica.

## 2. Entradas (`FDDInput`)
`features` (Skill 01), `ocupacao` (Skill 02), estados/temporizações da leitura,
`partidas_C1_h`/`partidas_C2_h`/`transicoes_estado_h`, `historico` (janelas),
`baselines` (opcional), `indice_efic_dia`, `tempo_para_SP_atual_min`.

## 3. Saídas (`FDDOutput`)
`diagnosticos[]` (código, descrição, severidade, confiança, evidências, ação,
`bloqueia_atuacao`), `inferencias[]` (diagnósticos fortes combinados),
`health_score` (0–100), `diagnostico_principal`, `risco_manutencao`.

## 4. Matriz FDD — cobertura
| Grupo | Regras | Requisito |
|-------|--------|-----------|
| Térmicas instantâneas | F01, F02, F15 | features atuais |
| Elétricas C1 | F05, F06, F09, F11 | features elétricas C1 |
| Elétricas C2 | F07, F08, F10, F12 | features elétricas C2 |
| Ambiental/ocupação | F17, F18 | TExt/UR/ocupação |
| Janela temporal | F03, F04 | `historico` (10–15 min) |
| Ciclagem | F13, F14, F16 | contadores/h |
| Baseline | F19, F20 | `baselines` + dia |

## 5. Inferência combinada
F07+F08 → elétrico C2 · F05+F06 → elétrico C1 · F01+F02+F20 → degradação/baixa
capacidade · F19+F20 → degradação progressiva · F03 → baixa vazão · F14+F15 → C2
agressiva · F18 → carga por ocupação · **F17 isolado → contexto ambiental (NÃO é falha)**.

## 6. Segurança
Diagnósticos elétricos de C1/C2 (desbalanceamento, sobrecorrente) marcam
`bloqueia_atuacao=True`. A Skill 05/Orquestrador não energizam a máquina afetada.

## 7. Health score
`100 − Σ peso(severidade)`; pesos: informativo 0 · baixo 5 · médio 12 · alto 25 · crítico 45.

## 8. Garantias
1. Saída válida contra `FDDOutput` (`scripts/validate_output.py`).
2. `health_score ∈ [0,100]`; severidades/confianças em domínio.
3. F17 isolado nunca vira falha; alta carga ambiental/ocupação é **contextualizada**.
4. Sem efeito sobre o PLC.

## 9. Validar
```bash
python skills/skill04_fdd/scripts/validate_output.py saida_fdd.json
```
Detalhes das regras: `references/domain_rules.md`.
