# Skill 02 — Ocupação / População da Sala

**Nome técnico:** `cinema-occupancy-estimator-skill` · **Versão:** 1.0.0
**Responsabilidade única:** estimar/validar o número de pessoas na sala e converter
ocupação em variável preditiva de carga térmica (sensível + latente).

## 1. Quando usar
Após a Skill 01, a cada ciclo. Ocupação é **variável crítica** de carga térmica:
afeta tempo de resposta, umidade e o dimensionamento de capacidade.

## 2. Entradas (`OcupacaoInput`)
`capacidade_sala`, `ingressos_vendidos`, `N_pessoas_medido` (opcional), horários da
sessão, `dia_semana`, `tipo_sessao`, `TRet/UR/Taxa_TRet/Taxa_UR` (Skill 01),
`historico_comparecimento`, `N_pessoas_anterior` (suavização), `alpha_suavizacao`.

## 3. Saídas (`OcupacaoOutput`)
`N_pessoas_estimado`, `taxa_ocupacao`, `fase_sessao`, `confianca_ocupacao`,
`fonte_estimativa`, `carga_ocupacao{sensivel, latente, impacto_UR}`.

## 4. Modelo híbrido
1. **Prior por fonte:** medição direta > bilheteria (`ingressos × fator × presença_fase`)
   > agenda.
2. **Fator de comparecimento** calibrável: base 0,85, ajustado por dia da semana,
   tipo de sessão e `historico_comparecimento`.
3. **Curva de fase:** entrada 50% · início 90% · sessão 100% · saída 30% · vazia 0%.
4. **Correção térmica:** TRet e UR subindo juntos ⇒ +10%; estáveis abaixo ⇒ −10%.
5. **Suavização temporal (EMA):** `n = α·n_novo + (1−α)·n_anterior`.

## 5. Inferência de fase
Se `fase_sessao` não vier, é inferida da agenda: `pré-entrada → entrada → início →
sessão → saída → limpeza` a partir de `horario_atual` vs início/fim (± janelas).

## 6. Confiança
Base pela fonte (direto 0,9 · bilheteria 0,6 · agenda 0,3); +0,1 se a térmica não
contradiz o prior; +0,05 com histórico. Teto 0,95.

## 7. Garantias
1. Saída válida contra `OcupacaoOutput` (`scripts/validate_output.py`).
2. `0 ≤ N_pessoas_estimado ≤ capacidade_sala`; `taxa_ocupacao ∈ [0,1]`.
3. `confianca_ocupacao ∈ [0,1]`. 4. Sem efeito sobre o PLC.

## 8. Validar
```bash
python skills/skill02_occupancy/scripts/validate_output.py saida_ocup.json
```
