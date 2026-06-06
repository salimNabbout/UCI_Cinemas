#!/usr/bin/env python3
"""
Demo de ponta a ponta: executa um ciclo do Orquestrador em 3 cenários.

    python examples/run_demo.py

Cenários:
  1. Operação normal (sala ocupada, clima quente) -> recomendação.
  2. Sensor inválido (TRet fora de faixa) -> bloqueio por dados inválidos.
  3. Diagnóstico elétrico crítico em C2 -> não recomenda estados com C2.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from common.schemas import LeituraBruta  # noqa: E402
from orchestrator import Orquestrador  # noqa: E402
from orchestrator.plc_interface import MockPLC  # noqa: E402
from skills.skill02_occupancy import OcupacaoInput  # noqa: E402
from common.schemas import FaseSessao  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def cenario_normal() -> LeituraBruta:
    anterior = LeituraBruta(
        timestamp="2026-06-06 20:14:00", sala_id="SALA_03",
        TRet=27.0, TIns=14.5, UR=57.0,
    )
    return LeituraBruta(
        timestamp="2026-06-06 20:15:00", sala_id="SALA_03",
        TRet=26.8, TIns=14.2, TExt=33.0, UR=60.0, SP=24.0,
        V1_C1=220, V2_C1=219, V3_C1=221, I1_C1=12.0, I2_C1=12.2, I3_C1=11.9,
        P_C1=7.0, Q_C1=2.0, S_C1=7.3,
        P_C2=0.0, Q_C2=0.0, S_C2=0.0,
        C1_ON=True, C2_ON=False, AUTO=True, PERMISSAO_GERAL=True, ALARME_CRITICO=False,
        intervalo_anterior_s=60, amostra_anterior=anterior,
        tempo_C1_ligada_s=600, tempo_C2_desligada_s=1200,
    )


def cenario_sensor_invalido() -> LeituraBruta:
    return LeituraBruta(
        timestamp="2026-06-06 20:16:00", sala_id="SALA_03",
        TRet=999.0, TIns=14.2, TExt=33.0, UR=60.0, SP=24.0,  # TRet fora de faixa
        C1_ON=True, C2_ON=False, AUTO=True, PERMISSAO_GERAL=True,
    )


def cenario_eletrico_critico_c2() -> LeituraBruta:
    return LeituraBruta(
        timestamp="2026-06-06 20:17:00", sala_id="SALA_03",
        TRet=28.5, TIns=15.0, TExt=36.0, UR=70.0, SP=24.0,
        V1_C1=220, V2_C1=220, V3_C1=220, I1_C1=12, I2_C1=12, I3_C1=12,
        P_C1=7.0, Q_C1=2.0, S_C1=7.3,
        # C2 ligada com forte desbalanceamento de corrente + sobrecorrente
        V1_C2=220, V2_C2=205, V3_C2=221, I1_C2=60, I2_C2=20, I3_C2=42,
        P_C2=14.0, Q_C2=6.0, S_C2=16.0,
        C1_ON=True, C2_ON=True, AUTO=True, PERMISSAO_GERAL=True,
        tempo_C1_ligada_s=900, tempo_C2_ligada_s=900,
    )


def rodar(titulo: str, leitura: LeituraBruta, ocup: OcupacaoInput | None = None):
    print("\n" + "=" * 70)
    print(f"CENARIO: {titulo}")
    print("=" * 70)
    plc = MockPLC(leitura)
    orq = Orquestrador(plc=plc)
    saida = orq.executar_ciclo(leitura, ocupacao_input=ocup)
    print("\n--- COMANDO SUPERVISORIO (enviado ao PLC) ---")
    print(json.dumps(saida.comando_supervisorio.model_dump(), indent=2, ensure_ascii=False))
    print("\n--- EXPLICACAO ---")
    print(saida.explicacao)
    if saida.diagnosticos:
        print("\n--- DIAGNOSTICOS ---")
        for d in saida.diagnosticos:
            print(f"  [{d.codigo}] {d.descricao} | sev={d.severidade.value} "
                  f"conf={d.confianca:.2f} bloqueia={d.bloqueia_atuacao}")
    return saida


def main() -> int:
    ocup = OcupacaoInput(
        sala_id="SALA_03", timestamp="2026-06-06 20:15:00",
        capacidade_sala=180, ingressos_vendidos=150,
        fase_sessao=FaseSessao.SESSAO_EM_ANDAMENTO,
        TRet=26.8, UR=60.0, Taxa_TRet=-0.2, Taxa_UR=0.3,
    )
    rodar("Operacao normal", cenario_normal(), ocup)
    rodar("Sensor invalido (TRet fora de faixa)", cenario_sensor_invalido())
    rodar("Diagnostico eletrico critico em C2", cenario_eletrico_critico_c2(), ocup)
    print("\nOK: demo concluido.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
