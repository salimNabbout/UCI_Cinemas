# Skill 05 — Otimização de Controle

**Nome técnico:** `hvac-control-optimization-skill` · **Versão:** 1.0.0
**Responsabilidade única:** avaliar S0..S3 (predições + diagnósticos + custo) e
recomendar o melhor estado, com bandas/offsets de controle e reason code.

## 1. Entradas (`OtimizacaoInput`)
`estado_atual`, `previsoes` (Skill 03), `diagnosticos[]` (Skill 04), `features`,
`ocupacao`, `SP`, `UR`, `TExt`.

## 2. Saídas (`OtimizacaoOutput`)
`estado_recomendado`, `acao`, `custos{S0..S3}`, `ganho_estimado`, `motivos`,
`riscos`, `confianca_otimizacao`, `reason_code_sugerido`, `banda_C1`, `banda_C2`,
`c2_entry_offset`, `sp_offset`.

## 3. Função custo
```
J = w_conforto·Erro + w_energia·Energia + w_overshoot·RiscoOver + w_ciclagem·PenCiclagem
  + w_manutencao·PenManut + w_saturacao·RiscoSat + w_ocupacao·PenOcupacao
```
Pesos em `config.pesos` (0.35/0.20/0.15/0.10/0.10/0.07/0.03). C2 recebe penalidade
de ciclagem maior (≈2× C1).

## 4. Regras obrigatórias (precedência)
0. **Viabilidade:** estado que energiza máquina com diagnóstico elétrico crítico ou
   bloqueada pelo PLC ⇒ custo ∞ (regras 7, 8).
1. **Overshoot alto** ⇒ reduzir capacidade (regra 9).
2. **Saturação alta** ⇒ aumentar capacidade (regra 10).
3. **Ajuste fino:** C1 perto do SP (regra 3).
4. **S3 restrito:** só recuperação / alta ocupação / alta carga externa / erro alto (regra 5).
5. **Custo-mínimo com anti-ciclagem:** manter estado se ganho < `ganho_minimo_troca` (regras 1, 2).
6. C2 evitada em operação curta (penalidade + tempos mínimos do PLC) (regra 6).

## 5. Bandas / offsets
`banda_C1/C2` (histerese), `c2_entry_offset` (°C acima do SP p/ liberar C2),
`sp_offset` (pré-resfriamento em pré-sessão com alta ocupação). Ciclagem
diagnosticada (F13/F14/F16) ou risco de overshoot ⇒ alarga banda / atrasa C2.

## 6. Garantias
1. Saída válida contra `OtimizacaoOutput` (`scripts/validate_output.py`).
2. Nunca recomenda estado que energize máquina com diagnóstico elétrico crítico.
3. `custos` cobre S0..S3; `confianca_otimizacao ∈ [0,1]`. Sem efeito no PLC.

## 7. Validar
```bash
python skills/skill05_optimization/scripts/validate_output.py saida_opt.json
```
