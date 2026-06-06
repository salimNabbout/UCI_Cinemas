# Skill 05 — Regras de Domínio

## C2 ≠ C1
C2 ≈ 2× a capacidade de C1. Consequências:
- penalidade de ciclagem ao alternar C2 é maior que ao alternar C1;
- C2 priorizada para carga média/alta; C1 para ajuste fino perto do SP;
- S3 (C1+C2) só para recuperação, alta ocupação, alta carga externa ou erro alto.

## Precedência de decisão
1. Viabilidade (elétrico crítico / bloqueio do PLC) — custo ∞.
2. Overshoot alto ⇒ reduzir capacidade.
3. Saturação alta ⇒ aumentar capacidade (limitada por regra de S3).
4. Ajuste fino com C1 perto do SP.
5. Restrição de S3.
6. Custo-mínimo com anti-ciclagem (manter se ganho < limiar).

## Anti-ciclagem
- `ganho_minimo_troca` (default 0,05): só troca se o ganho relativo de custo superar o limiar.
- Tempos mínimos do PLC são pré-checados pelo Orquestrador; a IA não propõe troca que os viole.

## Mapeamento de reason codes
S2: alta ocupação→302 · alta UR→303 · saturação vinda de S1→304 · C1 insuficiente→301.
S3: pré-sessão→401 · carga ext+int→403 · erro alto→402 · recuperação→400.
Reduzir: overshoot→500 · conforto atendido→501 · economia→502. Manter: 100/101/102.

## Bandas / offsets
Defaults em `config.bandas`. Ciclagem (F13/F14/F16) alarga bandas e atrasa C2; risco de
overshoot atrasa C2; pré-sessão com alta ocupação aplica `sp_offset` de pré-resfriamento.
