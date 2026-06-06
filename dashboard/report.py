"""
Gera o dashboard de auditoria (HTML autocontido) a partir do historiador SQLite.

KPIs: conforto, energia, ciclagem, health, confiança, % de recomendações aceitas.
Gráficos: TRet×SP e potência no tempo; reason codes; estados; diagnósticos FDD.
Tabela: últimas decisões auditadas (estado, ação, reason, confiança, explicação).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from html import escape
from pathlib import Path
from typing import List, Optional

from common.reason_codes import descrever
from dashboard.svg import bar_chart, line_chart


def _rows(con, q, params=()):
    con.row_factory = sqlite3.Row
    return con.execute(q, params).fetchall()


def _filtro(sala_id, desde, ate, col_ts):
    cond, params = "1=1", []
    if sala_id:
        cond += " AND sala_id=?"; params.append(sala_id)
    if desde:
        cond += f" AND {col_ts}>=?"; params.append(desde)
    if ate:
        cond += f" AND {col_ts}<=?"; params.append(ate)
    return cond, params


def _downsample(seq: list, alvo: int = 300) -> list:
    if len(seq) <= alvo:
        return seq
    passo = len(seq) / alvo
    return [seq[int(i * passo)] for i in range(alvo)]


def _card(titulo: str, valor: str, sub: str = "") -> str:
    return (f'<div class="card"><div class="ck">{escape(titulo)}</div>'
            f'<div class="cv">{escape(valor)}</div>'
            f'<div class="cs">{escape(sub)}</div></div>')


def gerar_html(con, sala_id: Optional[str] = None, desde: Optional[str] = None,
               ate: Optional[str] = None, gerado_em: Optional[str] = None) -> str:
    cond_d, p_d = _filtro(sala_id, desde, ate, "ts")
    cond_a, p_a = _filtro(sala_id, desde, ate, "ts_min")

    dec = _rows(con, f"SELECT * FROM decisoes WHERE {cond_d} ORDER BY ts", p_d)
    agg = _rows(con, f"SELECT * FROM agregados_1min WHERE {cond_a} ORDER BY ts_min", p_a)

    # ---------------- KPIs ----------------
    n_dec = len(dec)
    n_aceitas = sum(1 for r in dec if r["pode_atuar"])
    n_bloq = n_dec - n_aceitas
    pct_aceitas = (100 * n_aceitas / n_dec) if n_dec else 0.0
    conf_media = (sum(r["confianca"] for r in dec) / n_dec) if n_dec else 0.0

    tret_sp = [(r["TRet"], r["SP"]) for r in agg if r["TRet"] is not None and r["SP"] is not None]
    conforto = (100 * sum(1 for t, s in tret_sp if abs(t - s) <= 0.5) / len(tret_sp)) if tret_sp else 0.0
    energia = sum(r["energia_kWh"] for r in agg if r["energia_kWh"] is not None)
    dias = len({r["ts_min"][:10] for r in agg}) or 1
    transicoes = sum(r["n_transicoes"] or 0 for r in agg)
    healths = [r["health_score"] for r in agg if r["health_score"] is not None]
    health_med = (sum(healths) / len(healths)) if healths else None

    periodo = f'{dec[0]["ts"]} → {dec[-1]["ts"]}' if dec else (
        f'{agg[0]["ts_min"]} → {agg[-1]["ts_min"]}' if agg else "sem dados")

    cards = "".join([
        _card("Decisões", str(n_dec), periodo),
        _card("Recomendações aceitas", f"{pct_aceitas:.0f}%", f"{n_aceitas} de {n_dec}"),
        _card("Bloqueios (modo seguro)", str(n_bloq), ""),
        _card("Conforto (|TRet−SP|≤0,5)", f"{conforto:.0f}%", f"{len(tret_sp)} min"),
        _card("Energia", f"{energia:.1f} kWh", f"{energia/dias:.1f} kWh/dia · {dias} dia(s)"),
        _card("Transições de estado", str(transicoes), "anti-ciclagem"),
        _card("Health médio", f"{health_med:.0f}" if health_med is not None else "—", "0–100"),
        _card("Confiança média", f"{conf_media:.2f}", "0–1"),
    ])

    # ---------------- Séries temporais ----------------
    agg_ds = _downsample(agg)
    xs = [r["ts_min"][5:16] for r in agg_ds]  # MM-DD HH:MM
    serie_temp = line_chart(
        [{"label": "TRet", "color": "#dc2626", "values": [r["TRet"] for r in agg_ds]},
         {"label": "SP", "color": "#2563eb", "values": [r["SP"] for r in agg_ds]}],
        titulo="Temperatura de retorno vs setpoint (°C)", x_labels=xs, y_sufixo="")
    serie_pot = line_chart(
        [{"label": "P_total", "color": "#7c3aed", "values": [r["P_total"] for r in agg_ds]}],
        titulo="Potência total (kW)", x_labels=xs)

    # ---------------- Distribuições ----------------
    reasons: dict = {}
    for r in dec:
        if r["pode_atuar"]:
            reasons[r["reason_code"]] = reasons.get(r["reason_code"], 0) + 1
    rc_items = sorted(reasons.items(), key=lambda kv: -kv[1])[:8]
    g_reason = bar_chart([str(k) for k, _ in rc_items], [v for _, v in rc_items],
                         titulo="Reason codes (recomendações aceitas)", cor="#0891b2")

    blocks: dict = {}
    for r in dec:
        if not r["pode_atuar"] and r["block_reason"]:
            blocks[r["block_reason"]] = blocks.get(r["block_reason"], 0) + 1
    bk_items = sorted(blocks.items(), key=lambda kv: -kv[1])[:8]
    g_block = bar_chart([str(k) for k, _ in bk_items], [v for _, v in bk_items],
                        titulo="Motivos de bloqueio", cor="#b91c1c")

    estados: dict = {}
    for r in dec:
        estados[r["estado_recomendado"]] = estados.get(r["estado_recomendado"], 0) + 1
    est_keys = ["S0", "S1", "S2", "S3"]
    g_estado = bar_chart(est_keys, [estados.get(k, 0) for k in est_keys],
                         titulo="Estados recomendados", cor="#16a34a")

    diags: dict = {}
    for r in dec:
        try:
            for d in json.loads(r["diagnosticos_json"] or "[]"):
                diags[d["codigo"]] = diags.get(d["codigo"], 0) + 1
        except (json.JSONDecodeError, TypeError, KeyError):
            pass
    dg_items = sorted(diags.items(), key=lambda kv: -kv[1])[:10]
    g_diag = bar_chart([k for k, _ in dg_items], [v for _, v in dg_items],
                       titulo="Diagnósticos FDD", cor="#ea580c")

    # ---------------- Tabela de reason codes ----------------
    legenda = "".join(
        f"<tr><td>{k}</td><td>{v}</td><td>{escape(descrever(k))}</td></tr>"
        for k, v in sorted({**reasons, **blocks}.items()))

    # ---------------- Últimas decisões ----------------
    linhas = []
    for r in reversed(dec[-25:]):
        badge = "ok" if r["pode_atuar"] else "blk"
        code = r["reason_code"] if r["pode_atuar"] else r["block_reason"]
        linhas.append(
            f'<tr><td>{escape(r["ts"])}</td>'
            f'<td>{r["estado_atual"]}→{r["estado_recomendado"]}</td>'
            f'<td>{escape(r["acao"])}</td>'
            f'<td><span class="b {badge}">{code}</span></td>'
            f'<td>{r["confianca"]:.2f}</td>'
            f'<td class="exp">{escape((r["explicacao"] or "")[:160])}</td></tr>')
    tabela = "".join(linhas)

    gerado = gerado_em or "—"
    titulo_sala = sala_id or "todas as salas"

    return _TEMPLATE.format(
        sala=escape(titulo_sala), gerado=escape(gerado), cards=cards,
        serie_temp=serie_temp, serie_pot=serie_pot, g_reason=g_reason,
        g_block=g_block, g_estado=g_estado, g_diag=g_diag,
        legenda=legenda or '<tr><td colspan="3">—</td></tr>',
        tabela=tabela or '<tr><td colspan="6">sem decisões no período</td></tr>')


def gerar_dashboard(db_path: str, saida: str, sala_id: Optional[str] = None,
                    desde: Optional[str] = None, ate: Optional[str] = None,
                    gerado_em: Optional[str] = None) -> str:
    con = sqlite3.connect(db_path)
    try:
        html = gerar_html(con, sala_id, desde, ate, gerado_em)
    finally:
        con.close()
    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    Path(saida).write_text(html, encoding="utf-8")
    return saida


_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Auditoria HVAC — {sala}</title>
<style>
 body{{font-family:system-ui,Segoe UI,sans-serif;margin:0;background:#f1f5f9;color:#0f172a}}
 header{{background:#0f172a;color:#fff;padding:18px 24px}}
 header h1{{margin:0;font-size:18px}} header div{{font-size:12px;opacity:.8;margin-top:4px}}
 .wrap{{max-width:1180px;margin:0 auto;padding:20px}}
 .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:20px}}
 .card{{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px}}
 .ck{{font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:.04em}}
 .cv{{font-size:24px;font-weight:700;margin:4px 0}} .cs{{font-size:11px;color:#94a3b8}}
 .panel{{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;margin-bottom:16px}}
 .two{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
 @media(max-width:760px){{.two{{grid-template-columns:1fr}}}}
 table{{width:100%;border-collapse:collapse;font-size:12px}}
 th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid #eef2f7}}
 th{{color:#64748b;font-weight:600}} .exp{{color:#475569}}
 .b{{padding:2px 7px;border-radius:6px;color:#fff;font-weight:600;font-size:11px}}
 .b.ok{{background:#16a34a}} .b.blk{{background:#b91c1c}}
 h2{{font-size:14px;margin:0 0 8px}}
</style></head><body>
<header><h1>Painel de Auditoria — HVAC ({sala})</h1>
<div>Gerado em {gerado} · fonte: historiador SQLite</div></header>
<div class="wrap">
 <div class="grid">{cards}</div>
 <div class="panel">{serie_temp}</div>
 <div class="panel">{serie_pot}</div>
 <div class="two">
   <div class="panel">{g_estado}</div>
   <div class="panel">{g_reason}</div>
   <div class="panel">{g_block}</div>
   <div class="panel">{g_diag}</div>
 </div>
 <div class="panel"><h2>Legenda de reason / block codes</h2>
   <table><tr><th>Código</th><th>Ocorrências</th><th>Descrição</th></tr>{legenda}</table></div>
 <div class="panel"><h2>Últimas decisões (auditoria)</h2>
   <table><tr><th>Timestamp</th><th>Estado</th><th>Ação</th><th>Code</th>
   <th>Conf.</th><th>Explicação</th></tr>{tabela}</table></div>
</div></body></html>"""
