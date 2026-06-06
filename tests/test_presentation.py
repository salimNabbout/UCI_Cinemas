"""Testes do deck de apresentação (HTML autocontido)."""

from presentation import gerar_deck, gerar_deck_html
from presentation.deck import SLIDES


def test_html_autocontido_e_completo():
    html = gerar_deck_html(gerado_em="2026-06-06")
    assert html.startswith("<!DOCTYPE html>")
    # um <section class="slide"> por slide
    assert html.count('class="slide') == len(SLIDES)
    # navegação JS e barra de progresso embutidas (offline, sem CDN)
    assert "addEventListener('keydown'" in html
    assert "id=\"bar\"" in html
    assert "http://" not in html and "https://" not in html  # sem dependência externa
    # placeholders substituídos
    assert "{{SLIDES}}" not in html and "{{GERADO}}" not in html


def test_conteudo_chave_presente():
    html = gerar_deck_html()
    for termo in ("IA Supervisória", "O problema", "Segurança primeiro",
                  "Como funciona", "Decisão solicitada", "Etapa 1"):
        assert termo in html


def test_gerar_deck_escreve_arquivo(tmp_path):
    saida = tmp_path / "deck.html"
    caminho = gerar_deck(str(saida), gerado_em="2026-06-06")
    assert saida.exists()
    conteudo = saida.read_text(encoding="utf-8")
    assert "Decisão solicitada" in conteudo
