"""
Gerador de dados sintéticos do HVAC da sala de cinema.

Simula, minuto a minuto, por N dias:
  - ambiente (TExt, UR) com ciclo diário + ruído;
  - ocupação por agenda de sessões (com comparecimento aleatório por sessão);
  - um CONTROLADOR PLC de staging (S0..S3) com histerese e tempos mínimos;
  - um modelo térmico "verdadeiro" (RC) com ruído — DIFERENTE do modelo físico
    default da Skill 03, para que haja algo real a ser aprendido pelo ML;
  - grandezas elétricas por máquina coerentes com o estado;
  - degradação opcional no fim do período (para exercitar F19/F20 e baselines).

Determinístico via `seed`. Saída: pandas.DataFrame com 1 linha por minuto.

NOTA METODOLÓGICA: os dados refletem a dinâmica OBSERVADA sob o controle real.
Para previsões contrafactuais ("e se mantivéssemos o estado X?") o ideal é treinar
modelos condicionados ao estado ou filtrar trechos de estado constante — ver
ml/README.md. Aqui o estado entra como feature (`cap`), o que já permite avaliar
o efeito da capacidade, com a ressalva contrafactual documentada.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Tuple

import numpy as np
import pandas as pd

from common.config import CONFIG_PADRAO, ESTADO_PARA_RELES

DIAS_SEMANA = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
NIVEL_PARA_ESTADO = {0: "S0", 1: "S1", 2: "S2", 3: "S3"}


@dataclass
class ParamsSinteticos:
    n_dias: int = 30
    capacidade_sala: int = 180
    sp: float = 24.0
    # Agenda de sessões: (hora_inicio, duracao_min)
    sessoes: List[Tuple[float, int]] = field(
        default_factory=lambda: [(14.0, 120), (16.5, 120), (19.0, 120), (21.5, 120)])
    minutos_pre_entrada: int = 20
    minutos_pos_saida: int = 15
    # Modelo térmico "verdadeiro" (a ser aprendido) — difere do default da Skill 03.
    k_ext: float = 0.013
    q_pessoas: float = 0.030
    q_ur: float = 0.005
    cooling_por_capacidade: float = 0.052
    ruido_TRet: float = 0.04
    # Degradação progressiva no fim do período (fração final dos dias).
    degradar_fracao_final: float = 0.0     # ex.: 0.2 degrada os últimos 20% dos dias
    degradacao_intensidade: float = 0.25   # reduz cooling em até 25%
    data_base: str = "2026-01-05"          # uma segunda-feira


def _deltaT_estado(nivel: int, rng) -> float:
    if nivel == 0:
        return max(0.2, 0.4 + rng.normal(0, 0.1))
    return 4.0 + 2.5 * nivel + rng.normal(0, 0.3)


def _eletrica(maquina: str, ligada: bool, rng) -> dict:
    nom = CONFIG_PADRAO.nominais
    if not ligada:
        return {f"V1_{maquina}": 0.0, f"V2_{maquina}": 0.0, f"V3_{maquina}": 0.0,
                f"I1_{maquina}": 0.0, f"I2_{maquina}": 0.0, f"I3_{maquina}": 0.0,
                f"P_{maquina}": 0.0, f"Q_{maquina}": 0.0, f"S_{maquina}": 0.0}
    i_nom = nom.I_nom_C1 if maquina == "C1" else nom.I_nom_C2
    p_nom = nom.P_nom_C1_kW if maquina == "C1" else nom.P_nom_C2_kW
    base_i = i_nom * rng.uniform(0.92, 1.0)
    # pequeno desbalanceamento normal
    i = [base_i * (1 + rng.normal(0, 0.01)) for _ in range(3)]
    v = [220.0 * (1 + rng.normal(0, 0.005)) for _ in range(3)]
    p = p_nom * rng.uniform(0.92, 1.03)
    fp = rng.uniform(0.88, 0.95)
    s = p / fp
    q = math.sqrt(max(s * s - p * p, 0.0))
    return {f"V1_{maquina}": v[0], f"V2_{maquina}": v[1], f"V3_{maquina}": v[2],
            f"I1_{maquina}": i[0], f"I2_{maquina}": i[1], f"I3_{maquina}": i[2],
            f"P_{maquina}": p, f"Q_{maquina}": q, f"S_{maquina}": s}


def _ocupacao(minuto_dia: int, p: ParamsSinteticos, att_por_sessao: dict) -> Tuple[int, str]:
    """Retorna (n_pessoas, fase) no minuto do dia."""
    for idx, (h_ini, dur) in enumerate(p.sessoes):
        ini = int(h_ini * 60)
        fim = ini + dur
        att = att_por_sessao[idx]
        cheio = att * p.capacidade_sala
        if ini - p.minutos_pre_entrada <= minuto_dia < ini:
            frac = (minuto_dia - (ini - p.minutos_pre_entrada)) / p.minutos_pre_entrada
            return int(cheio * 0.6 * frac), "entrada_publico"
        if ini <= minuto_dia < ini + 5:
            return int(cheio * 0.9), "inicio_sessao"
        if ini + 5 <= minuto_dia <= fim:
            return int(cheio), "sessao_em_andamento"
        if fim < minuto_dia <= fim + p.minutos_pos_saida:
            frac = 1 - (minuto_dia - fim) / p.minutos_pos_saida
            return int(cheio * 0.3 * frac), "saida_publico"
    return 0, "sala_vazia"


class _ControladorPLC:
    """Staging S0..S3 por histerese de erro, com tempos mínimos (anti-ciclagem)."""

    def __init__(self):
        t = CONFIG_PADRAO.tempos_minimos
        self.min_on = {"C1": t.C1_ligada_min_s / 60, "C2": t.C2_ligada_min_s / 60}
        self.min_off = {"C1": t.C1_desligada_min_s / 60, "C2": t.C2_desligada_min_s / 60}
        self.c1 = False
        self.c2 = False
        self.t_on = {"C1": 1e9, "C2": 1e9}   # minutos ligada
        self.t_off = {"C1": 1e9, "C2": 1e9}  # minutos desligada

    def _nivel(self) -> int:
        return {(False, False): 0, (True, False): 1,
                (False, True): 2, (True, True): 3}[(self.c1, self.c2)]

    def _pode(self, maq: str, ligar: bool) -> bool:
        if ligar:
            return self.t_off[maq] >= self.min_off[maq]
        return self.t_on[maq] >= self.min_on[maq]

    def passo(self, erro: float, taxa_ocup: float) -> Tuple[bool, bool]:
        # alvo por histerese
        if erro > 1.8 or (taxa_ocup > 0.7 and erro > 1.0):
            alvo = 3
        elif erro > 0.9:
            alvo = 2
        elif erro > 0.35:
            alvo = 1
        elif erro < -0.3:
            alvo = max(0, self._nivel() - 1)
        else:
            alvo = self._nivel()

        atual = self._nivel()
        if alvo > atual:
            novo = atual + 1
        elif alvo < atual:
            novo = atual - 1
        else:
            novo = atual

        if novo != atual:
            c1_n, c2_n = ESTADO_PARA_RELES[NIVEL_PARA_ESTADO[novo]]
            ok = True
            for maq, (cur, nxt) in (("C1", (self.c1, c1_n)), ("C2", (self.c2, c2_n))):
                if cur != nxt and not self._pode(maq, ligar=nxt):
                    ok = False
            if ok:
                for maq, (cur, nxt) in (("C1", (self.c1, c1_n)), ("C2", (self.c2, c2_n))):
                    if cur != nxt:
                        self.t_on[maq] = 0.0 if nxt else self.t_on[maq]
                        self.t_off[maq] = 0.0 if not nxt else self.t_off[maq]
                self.c1, self.c2 = c1_n, c2_n

        # atualiza temporizadores (1 min)
        for maq, on in (("C1", self.c1), ("C2", self.c2)):
            if on:
                self.t_on[maq] += 1
                self.t_off[maq] = 0.0
            else:
                self.t_off[maq] += 1
                self.t_on[maq] = 0.0
        return self.c1, self.c2


def gerar(params: ParamsSinteticos = ParamsSinteticos(), seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    base = datetime.strptime(params.data_base, "%Y-%m-%d")
    cap_total = CONFIG_PADRAO.nominais.P_nominal_total_kW
    ctrl = _ControladorPLC()
    TRet = params.sp + 1.5
    linhas = []
    partidas_C1, partidas_C2, transicoes = [], [], []  # minutos absolutos de eventos
    prev_estado = "S0"
    minuto_abs = 0
    n_degr = int(params.n_dias * (1 - params.degradar_fracao_final))

    for dia in range(params.n_dias):
        att = {i: float(np.clip(rng.normal(0.7, 0.18), 0.2, 0.98))
               for i in range(len(params.sessoes))}
        dow = DIAS_SEMANA[(base + timedelta(days=dia)).weekday()]
        if dow in ("sexta", "sabado", "domingo"):
            att = {i: min(v * 1.1, 0.98) for i, v in att.items()}
        # fator de degradação do dia
        degr = 1.0
        if params.degradar_fracao_final > 0 and dia >= n_degr:
            prog = (dia - n_degr) / max(params.n_dias - n_degr, 1)
            degr = 1.0 - params.degradacao_intensidade * prog

        for minuto_dia in range(1440):
            hora = minuto_dia / 60.0
            TExt = float(np.clip(28 + 6 * math.sin(2 * math.pi * (hora - 15) / 24)
                                 + rng.normal(0, 0.6) + 1.5 * math.sin(dia / 3.0), 16, 42))
            n_pessoas, fase = _ocupacao(minuto_dia, params, att)
            taxa = n_pessoas / params.capacidade_sala
            UR = float(np.clip(55 - 0.5 * (TExt - 28) + 0.06 * n_pessoas
                               + rng.normal(0, 1.5), 30, 95))

            erro = TRet - params.sp
            c1, c2 = ctrl.passo(erro, taxa)
            nivel = {(False, False): 0, (True, False): 1,
                     (False, True): 2, (True, True): 3}[(c1, c2)]
            estado = NIVEL_PARA_ESTADO[nivel]
            cap = float(nivel)

            # eventos de ciclagem
            if estado != prev_estado:
                transicoes.append(minuto_abs)
                pc1, pc2 = ESTADO_PARA_RELES[prev_estado]
                if not pc1 and c1:
                    partidas_C1.append(minuto_abs)
                if not pc2 and c2:
                    partidas_C2.append(minuto_abs)
            prev_estado = estado

            # dinâmica térmica "verdadeira"
            n_norm = min(taxa, 1.0)
            ur_norm = (UR - 50.0) / 50.0
            dT = (params.k_ext * (TExt - TRet) + params.q_pessoas * n_norm
                  + params.q_ur * ur_norm
                  - params.cooling_por_capacidade * degr * cap
                  + rng.normal(0, params.ruido_TRet))
            TRet = float(np.clip(TRet + dT, 16, 40))
            DeltaT = _deltaT_estado(nivel, rng) * (degr if nivel > 0 else 1.0)
            TIns = TRet - DeltaT

            elet = {**_eletrica("C1", c1, rng), **_eletrica("C2", c2, rng)}
            P_total = elet["P_C1"] + elet["P_C2"]
            indice_efic = (100.0 * DeltaT / P_total) if P_total > 0 else np.nan

            # contagens rolantes (última hora)
            corte = minuto_abs - 60
            partidas_C1 = [m for m in partidas_C1 if m > corte]
            partidas_C2 = [m for m in partidas_C2 if m > corte]
            transicoes = [m for m in transicoes if m > corte]

            ts = (base + timedelta(minutes=minuto_abs)).strftime("%Y-%m-%d %H:%M:%S")
            linhas.append({
                "timestamp": ts, "dia": dia, "minuto_dia": minuto_dia, "dow": dow,
                "TRet": TRet, "TIns": TIns, "TExt": TExt, "UR": UR, "SP": params.sp,
                "DeltaT": DeltaT, "Erro_SP": TRet - params.sp,
                "C1_ON": c1, "C2_ON": c2, "estado": estado, "cap": cap,
                "N_pessoas": n_pessoas, "taxa_ocupacao": taxa, "fase": fase,
                "P_total": P_total, "Indice_Efic": indice_efic,
                "partidas_C1_h": len(partidas_C1), "partidas_C2_h": len(partidas_C2),
                "transicoes_h": len(transicoes),
                **elet,
            })
            minuto_abs += 1

    df = pd.DataFrame(linhas)
    # taxa de variação de TRet por minuto
    df["Taxa_TRet"] = df["TRet"].diff().fillna(0.0)
    return df
