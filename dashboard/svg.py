"""
Gráficos SVG mínimos em Python puro (sem dependências, sem JS).

Funções retornam strings SVG embutíveis no HTML. Tratam dados vazios e lacunas
(None) com elegância. Paleta sóbria adequada a um painel de operação.
"""

from __future__ import annotations

from html import escape
from typing import List, Optional, Sequence, Tuple

COR_GRID = "#e3e8ef"
COR_EIXO = "#94a3b8"
COR_TEXTO = "#334155"


def _fmt(v: float) -> str:
    return f"{v:.1f}" if abs(v) < 1000 else f"{v:.0f}"


def line_chart(series: List[dict], width: int = 720, height: int = 240,
               titulo: str = "", x_labels: Optional[Sequence[str]] = None,
               y_sufixo: str = "") -> str:
    """
    series: [{"label": str, "color": str, "values": [float|None, ...]}]
    Todas as séries devem ter o mesmo comprimento N (alinhadas por índice).
    """
    m = 40  # margem
    plot_w, plot_h = width - 2 * m, height - 2 * m
    todos = [v for s in series for v in s["values"] if v is not None]
    if not todos:
        return _vazio(width, height, titulo)
    ymin, ymax = min(todos), max(todos)
    if ymin == ymax:
        ymin, ymax = ymin - 1, ymax + 1
    pad = (ymax - ymin) * 0.1
    ymin, ymax = ymin - pad, ymax + pad
    n = max(len(series[0]["values"]), 2)

    def X(i): return m + (plot_w * i / (n - 1))
    def Y(v): return m + plot_h * (1 - (v - ymin) / (ymax - ymin))

    partes = [f'<svg viewBox="0 0 {width} {height}" width="100%" '
              f'style="max-width:{width}px" font-family="system-ui,sans-serif">']
    if titulo:
        partes.append(f'<text x="{m}" y="20" font-size="13" font-weight="600" '
                      f'fill="{COR_TEXTO}">{escape(titulo)}</text>')
    # grade + rótulos Y
    for k in range(5):
        val = ymin + (ymax - ymin) * k / 4
        y = Y(val)
        partes.append(f'<line x1="{m}" y1="{y:.1f}" x2="{m+plot_w}" y2="{y:.1f}" '
                      f'stroke="{COR_GRID}"/>')
        partes.append(f'<text x="{m-6}" y="{y+3:.1f}" font-size="10" text-anchor="end" '
                      f'fill="{COR_EIXO}">{_fmt(val)}{y_sufixo}</text>')
    # séries (quebra em None)
    for s in series:
        seg: List[Tuple[float, float]] = []
        for i, v in enumerate(s["values"]):
            if v is None:
                if len(seg) > 1:
                    partes.append(_poly(seg, s["color"]))
                seg = []
            else:
                seg.append((X(i), Y(v)))
        if len(seg) > 1:
            partes.append(_poly(seg, s["color"]))
    # rótulos X
    if x_labels:
        idxs = sorted(set([0, n // 2, n - 1]))
        for i in idxs:
            if 0 <= i < len(x_labels):
                partes.append(
                    f'<text x="{X(i):.1f}" y="{height-8}" font-size="9" '
                    f'text-anchor="middle" fill="{COR_EIXO}">{escape(str(x_labels[i]))}</text>')
    # legenda
    lx = m
    for s in series:
        partes.append(f'<rect x="{lx}" y="{height-26}" width="10" height="10" '
                      f'fill="{s["color"]}"/>')
        partes.append(f'<text x="{lx+14}" y="{height-17}" font-size="10" '
                      f'fill="{COR_TEXTO}">{escape(s["label"])}</text>')
        lx += 16 + 8 * len(s["label"]) + 14
    partes.append("</svg>")
    return "".join(partes)


def _poly(pts: List[Tuple[float, float]], cor: str) -> str:
    d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return f'<polyline points="{d}" fill="none" stroke="{cor}" stroke-width="2"/>'


def bar_chart(categorias: Sequence[str], valores: Sequence[float],
              width: int = 720, height: int = 240, titulo: str = "",
              cor: str = "#2563eb") -> str:
    if not categorias:
        return _vazio(width, height, titulo)
    m = 40
    plot_w, plot_h = width - 2 * m, height - 2 * m - 20
    vmax = max(valores) if max(valores) > 0 else 1
    n = len(categorias)
    bw = plot_w / n * 0.7
    gap = plot_w / n
    partes = [f'<svg viewBox="0 0 {width} {height}" width="100%" '
              f'style="max-width:{width}px" font-family="system-ui,sans-serif">']
    if titulo:
        partes.append(f'<text x="{m}" y="20" font-size="13" font-weight="600" '
                      f'fill="{COR_TEXTO}">{escape(titulo)}</text>')
    base = m + plot_h
    for i, (c, v) in enumerate(zip(categorias, valores)):
        h = plot_h * (v / vmax)
        x = m + gap * i + (gap - bw) / 2
        y = base - h
        partes.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h:.1f}" '
                      f'fill="{cor}" rx="2"/>')
        partes.append(f'<text x="{x+bw/2:.1f}" y="{y-4:.1f}" font-size="10" '
                      f'text-anchor="middle" fill="{COR_TEXTO}">{_fmt(v)}</text>')
        partes.append(f'<text x="{x+bw/2:.1f}" y="{base+14:.1f}" font-size="9" '
                      f'text-anchor="middle" fill="{COR_EIXO}">{escape(str(c))}</text>')
    partes.append("</svg>")
    return "".join(partes)


def _vazio(width: int, height: int, titulo: str) -> str:
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" '
            f'style="max-width:{width}px" font-family="system-ui,sans-serif">'
            f'<text x="{width/2}" y="{height/2}" font-size="12" text-anchor="middle" '
            f'fill="{COR_EIXO}">{escape(titulo)} — sem dados no período</text></svg>')
