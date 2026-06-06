# Skill 01 — Aquisição e Contexto

**Nome técnico:** `hvac-data-context-skill`
**Versão:** 1.0.0
**Responsabilidade única:** validar dados, limpar ruídos, calcular features primárias e identificar o estado operacional atual (S0..S3).

> Esta Skill é o **padrão de referência** da arquitetura. As Skills 02–06 seguem a mesma estrutura de pastas, contratos e validação.

---

## 1. Quando a Skill deve ser usada

Sempre como **primeira etapa** do ciclo do Orquestrador, a cada 60 s, antes de qualquer predição, diagnóstico ou otimização. Se esta Skill reprovar os dados, o ciclo é interrompido em modo seguro e nenhuma recomendação é enviada ao PLC.

## 2. Entradas esperadas

Leitura instantânea do PLC + medidores elétricos (`LeituraBruta`). Campos principais: `timestamp`, `sala_id`, térmicas (`TRet`, `TIns`, `TExt`, `UR`, `SP`), elétricas C1/C2 (V/I/P/Q/S por fase), estados/permissões (`C1_ON`, `C2_ON`, `AUTO`, `PERMISSAO_GERAL`, `ALARME_CRITICO`). Opcionalmente `amostra_anterior` + `intervalo_anterior_s` (para taxas) e contadores de ciclagem. Ver `references/input_schema.md`.

## 3. Saídas obrigatórias

`ContextoOutput`: `dados_validos`, `sensores_invalidos[]`, `qualidade_dados` (boa|media|ruim), `estado_atual` (S0..S3), `features{}` e `bloqueios[]`. Ver `references/output_schema.md`.

## 4. Regras de validação

- Faixas físicas plausíveis (parametrizáveis em `common/config.py`):
  - TRet 10–45 °C · TIns 5–35 °C · TExt 0–50 °C · UR 10–100 % · SP 16–30 °C.
- Sensor **ausente** (None) ou **fora de faixa** → entra em `sensores_invalidos`.
- Sensor **travado** (valor idêntico ao anterior em TRet/TIns/UR) → aviso de qualidade (não invalida).
- Máquina ligada sem nenhuma grandeza elétrica → aviso de qualidade.
- Sensores principais = **TRet, TIns, SP**. Se algum for inválido → `dados_validos=False`.

## 5. Regras de segurança

- A Skill **não comanda nada** no PLC. Apenas reporta contexto e bloqueios.
- `dados_validos=False` obriga o Orquestrador a bloquear a recomendação (reason 601/607).
- Features dependentes de grandezas ausentes ficam `None`/`0.0` — **nunca** valores inventados.
- `ALARME_CRITICO`, `AUTO=0`, `PERMISSAO_GERAL=0` são propagados em `bloqueios[]`.

## 6. Exemplo de entrada

```json
{
  "timestamp": "2026-06-06 20:15:00",
  "sala_id": "SALA_03",
  "TRet": 26.4, "TIns": 14.2, "TExt": 31.0, "UR": 58.0, "SP": 24.0,
  "V1_C1": 220, "V2_C1": 219, "V3_C1": 221,
  "I1_C1": 12.0, "I2_C1": 12.3, "I3_C1": 11.8,
  "P_C1": 7.1, "Q_C1": 2.0, "S_C1": 7.4,
  "P_C2": 0.0, "Q_C2": 0.0, "S_C2": 0.0,
  "C1_ON": true, "C2_ON": false,
  "AUTO": true, "PERMISSAO_GERAL": true, "ALARME_CRITICO": false,
  "intervalo_anterior_s": 60,
  "amostra_anterior": { "timestamp": "2026-06-06 20:14:00", "sala_id": "SALA_03", "TRet": 26.7, "TIns": 14.3, "UR": 57.5 }
}
```

## 7. Exemplo de saída

```json
{
  "sala_id": "SALA_03",
  "timestamp": "2026-06-06 20:15:00",
  "dados_validos": true,
  "sensores_invalidos": [],
  "qualidade_dados": "boa",
  "estado_atual": "S1",
  "features": {
    "DeltaT": 12.2, "Erro_SP": 2.4, "Erro_abs_SP": 2.4,
    "P_total_kW": 7.1, "FP_C1": 0.959, "FP_total": 0.959,
    "Desbal_V_C1": 0.454, "Desbal_I_C1": 2.46,
    "Indice_Efic": 171.8, "Taxa_TRet": -0.3, "Taxa_UR": 0.5
  },
  "bloqueios": []
}
```

## 8. Erros / bloqueios possíveis

| Situação | Efeito |
|----------|--------|
| TRet/TIns/SP ausente ou fora de faixa | `dados_validos=False`, bloqueio (reason 601/607) |
| ALARME_CRITICO=1 | bloqueio propagado (reason 600) |
| AUTO=0 / PERMISSAO_GERAL=0 | bloqueio propagado (reason 608/609) |
| Sensor travado / elétrica indisponível | `qualidade_dados` rebaixada (média) |

## 9. Garantias

1. Saída **sempre** válida contra `ContextoOutput` (verificada por `scripts/validate_output.py`).
2. `Erro_abs_SP == |Erro_SP|`, `P_total_kW >= 0`, `FP ∈ [0, 1.05]`.
3. `dados_validos=False` **sempre** acompanha pelo menos um item em `bloqueios`.
4. Nenhum efeito colateral sobre o PLC.

## 10. Como validar a saída

```bash
python skills/skill01_data_context/scripts/validate_output.py saida.json
```
