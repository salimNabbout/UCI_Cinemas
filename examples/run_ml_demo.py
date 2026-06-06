#!/usr/bin/env python3
"""
Demo integrado: Orquestrador com o preditor de ML acoplado + baselines.

Pré-requisitos (rode antes):
    python scripts/gen_synthetic.py --dias 30 --degradar 0.2
    python scripts/build_baselines.py
    python scripts/train_models.py

Mostra:
  - previsões da Skill 03 com modelo FÍSICO vs modelo de ML para o mesmo contexto;
  - um ciclo completo do Orquestrador usando o ML + baselines (F19/F20 habilitados).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from common.history import Baselines  # noqa: E402
from common.schemas import (EstadoOperacional, FaseSessao, Features,  # noqa: E402
                            LeituraBruta, OcupacaoOutput)
from ml.predictor import CFPreditor, MLPreditor  # noqa: E402
from orchestrator import Orquestrador  # noqa: E402
from skills.skill02_occupancy import OcupacaoInput  # noqa: E402
from skills.skill03_prediction import PredictionSkill, PredicaoInput  # noqa: E402


def main() -> int:
    modelo = _RAIZ / "models/predictor.joblib"
    baselines_path = _RAIZ / "models/baselines.json"
    if not modelo.exists():
        print("Modelo não encontrado. Rode os scripts de gen/train primeiro.")
        return 1

    pred = MLPreditor.carregar(str(modelo))
    print("Métrica de treino (TRet 15min):",
          pred.metricas.get("TRet", {}).get(15, {}).get("ml"))

    ctx_pred = PredicaoInput(
        sala_id="S", timestamp="2026-01-19 21:30:00", estado_atual=EstadoOperacional.S1,
        features=Features(DeltaT=9.0, Erro_SP=2.5, Erro_abs_SP=2.5, Taxa_TRet=0.1,
                          P_total_kW=7.0),
        ocupacao=OcupacaoOutput(N_pessoas_estimado=140, taxa_ocupacao=0.78,
                                fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO,
                                confianca_ocupacao=0.7),
        TExt=34.0, TRet=26.5, SP=24.0, UR=68.0)

    print("\n--- Skill 03: TRet 15min por estado (mesmas condicoes) ---")
    fis = PredictionSkill().run(ctx_pred)
    mlp = PredictionSkill(preditor_ml=pred).run(ctx_pred)
    cf_path = _RAIZ / "models/predictor_cf.joblib"
    cfp = CFPreditor.carregar(str(cf_path)) if cf_path.exists() else None
    mlcf = PredictionSkill(preditor_ml=cfp).run(ctx_pred) if cfp else None
    print(f"{'estado':>6} | {'fisico':>8} | {'ML-global':>10} | {'ML-CF':>8}")
    for e in ("S0", "S1", "S2", "S3"):
        cf_val = f"{mlcf.previsoes_por_estado[e].TRet_15min:8.2f}" if mlcf else "   n/d"
        print(f"{e:>6} | {fis.previsoes_por_estado[e].TRet_15min:>8.2f} | "
              f"{mlp.previsoes_por_estado[e].TRet_15min:>10.2f} | {cf_val}")
    print("Obs: ML-global quase nao diferencia estados (limitacao contrafactual);")
    print("     ML-CF e fisico mostram a separacao S0>S1>S2>S3 esperada.")

    # Ciclo completo com ML + baselines
    baselines = (Baselines.model_validate_json(baselines_path.read_text(encoding="utf-8"))
                 if baselines_path.exists() else None)
    leitura = LeituraBruta(
        timestamp="2026-01-19 21:30:00", sala_id="S", TRet=26.5, TIns=17.5,
        TExt=34.0, UR=68.0, SP=24.0, P_C1=7.0, S_C1=7.4, C1_ON=True,
        tempo_C1_ligada_s=900, tempo_C2_desligada_s=1200, partidas_C1_h=2)
    ocup = OcupacaoInput(sala_id="S", timestamp=leitura.timestamp, capacidade_sala=180,
                         ingressos_vendidos=160, fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO,
                         TRet=26.5, UR=68.0)
    orq = Orquestrador(preditor_ml=(cfp or pred))   # prefere o contrafactual
    saida = orq.executar_ciclo(leitura, ocupacao_input=ocup, baselines=baselines,
                               indice_efic_dia=130.0)
    print("\n--- CICLO COMPLETO (ML-CF + baselines) ---")
    print(json.dumps(saida.comando_supervisorio.model_dump(), indent=2, ensure_ascii=False))
    print("Explicacao:", saida.explicacao)
    print("Diagnosticos:", [d.codigo for d in saida.diagnosticos] or "nenhum")
    print("\nOK: demo ML concluido.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
