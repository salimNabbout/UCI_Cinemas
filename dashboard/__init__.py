"""
Dashboard de auditoria: gera um HTML autocontido a partir do historiador SQLite.

Gráficos em SVG puro (sem JS/CDN) → funciona offline no servidor local do cinema.
"""

from .report import gerar_html, gerar_dashboard

__all__ = ["gerar_html", "gerar_dashboard"]
