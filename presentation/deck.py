"""
Gera o deck de apresentação (resumo executivo) como HTML autocontido.

- Offline: sem CDN, sem servidor. CSS + JS mínimo embutidos.
- Navegação: setas ←/→, espaço, PageUp/Down, clique. Barra de progresso e contador.
- Impressão: cada slide vira uma página (Ctrl+P → "Salvar como PDF").

O conteúdo dos slides é dado estruturado em `SLIDES`, fácil de manter.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

# Cada slide: (classe, título, html_do_corpo). classe "" = conteúdo; "capa"/"cta" = especiais.
SLIDES: List[Tuple[str, str, str]] = [
    ("capa", "IA Supervisória para HVAC de Salas de Cinema",
     "<p class='sub'>Otimização térmica e energética + manutenção preditiva</p>"
     "<p class='sub2'>Camada de IA sobre o PLC IDEC FT2J — a IA recomenda, o PLC decide</p>"),

    ("", "O problema",
     "<p>O controle atual é <b>reativo</b>: liga/desliga comparando a temperatura ao "
     "setpoint, sem prever o futuro nem considerar a <b>lotação</b> da sala.</p>"
     "<ul>"
     "<li><b>Desconforto</b> em sessões cheias — a sala esquenta antes do controle reagir.</li>"
     "<li><b>Desperdício de energia</b> — capacidade na hora errada; sobre-resfriamento.</li>"
     "<li><b>Desgaste</b> por liga/desliga excessivo (ciclagem), sobretudo da C2.</li>"
     "<li><b>Manutenção corretiva</b> — falhas percebidas tarde demais.</li>"
     "</ul>"),

    ("", "A solução",
     "<p>Uma camada de <b>IA supervisória</b> que observa a sala, <b>prevê</b> o "
     "comportamento térmico/energético, <b>diagnostica</b> falhas e <b>recomenda</b> o "
     "melhor modo de operação.</p>"
     "<div class='box'>A IA <b>sugere</b>; o <b>PLC FT2J decide e aciona</b>. "
     "A IA nunca liga um contator. Se a IA falhar, o PLC opera sozinho com segurança.</div>"),

    ("", "Segurança primeiro",
     "<ul>"
     "<li>O <b>PLC é a única autoridade</b> sobre as saídas físicas e a segurança.</li>"
     "<li>A IA só escreve <b>recomendações</b>; o PLC aplica apenas se passarem por "
     "todos os intertravamentos (tempos mínimos, anti-ciclagem, alarme, falha elétrica).</li>"
     "<li><b>Watchdog</b>: IA travada ou atrasada → PLC volta ao controle base.</li>"
     "<li><b>Defesa em profundidade</b>: a segurança não depende de um só componente.</li>"
     "<li><b>14 testes de aceitação</b> (T01–T14) antes de qualquer atuação.</li>"
     "</ul>"),

    ("", "Como funciona",
     "<ol class='passos'>"
     "<li><b>Lê</b> sensores, medidores elétricos e a bilheteria/ocupação.</li>"
     "<li><b>Estima</b> quantas pessoas há na sala (carga térmica real).</li>"
     "<li><b>Prevê</b> temperatura e consumo nos próximos 5–60 min para cada modo.</li>"
     "<li><b>Diagnostica</b> falhas térmicas e elétricas (20 regras + análise combinada).</li>"
     "<li><b>Escolhe</b> o modo de menor custo (conforto × energia × desgaste × manutenção).</li>"
     "<li><b>Recomenda</b> ao PLC, com justificativa auditável — e <b>bloqueia</b> se houver risco.</li>"
     "</ol>"),

    ("", "Diferenciais",
     "<ul>"
     "<li>Considera a <b>lotação da sala</b> como carga térmica (sensível + latente).</li>"
     "<li>Trata <b>C2 ≈ 2× C1</b> — proteção e custos diferentes para a máquina maior.</li>"
     "<li><b>Prevê e simula</b> cenários; não é só comparação instantânea.</li>"
     "<li>Cada decisão é <b>explicável e auditável</b> (código de motivo + justificativa).</li>"
     "<li>Roda em <b>servidor local/edge</b>, <b>sem nuvem</b> e sem internet.</li>"
     "</ul>"),

    ("", "Evidências de validação",
     "<p>Construído e testado de ponta a ponta com dados sintéticos realistas:</p>"
     "<table>"
     "<tr><th>Indicador</th><th>Resultado</th></tr>"
     "<tr><td>Erro de previsão de temperatura (15 min)</td><td><b>0,13 °C</b> (meta ≤ 0,5 °C)</td></tr>"
     "<tr><td>Ganho sobre o modelo físico simples (60 min)</td><td><b>+84%</b></td></tr>"
     "<tr><td>Regras de diagnóstico (FDD)</td><td><b>20</b> + análise combinada</td></tr>"
     "<tr><td>Testes automatizados</td><td><b>71</b> + 6 validadores de contrato</td></tr>"
     "</table>"),

    ("", "Benefícios esperados (metas a medir)",
     "<table>"
     "<tr><th>Dimensão</th><th>Hipótese de ganho</th><th>Como mediremos</th></tr>"
     "<tr><td>Conforto</td><td>mais tempo na faixa do setpoint</td><td>% do tempo em ±0,5 °C</td></tr>"
     "<tr><td>Energia</td><td>menos consumo sem perder conforto</td><td>kWh/dia comparável</td></tr>"
     "<tr><td>Vida útil</td><td>menos ciclagem da C2</td><td>partidas/h da C2</td></tr>"
     "<tr><td>Manutenção</td><td>preditiva em vez de corretiva</td><td>falhas antecipadas</td></tr>"
     "</table>"
     "<p class='nota'>Ganhos serão <b>quantificados na fase de sombra</b> (sem atuar). "
     "Nada é prometido sem medição.</p>"),

    ("", "Implantação de baixo risco — 4 etapas",
     "<table>"
     "<tr><th>Etapa</th><th>O que acontece</th><th>Risco</th></tr>"
     "<tr><td>0. Bancada</td><td>testes sem potência; comunicação e segurança</td><td>nulo</td></tr>"
     "<tr><td>1. Sombra (≥30 dias)</td><td>IA só observa e registra; <b>não atua</b></td><td>nulo</td></tr>"
     "<tr><td>2. Assistido</td><td>IA sugere; <b>operador confirma</b></td><td>baixo</td></tr>"
     "<tr><td>3. Automático supervisionado</td><td>IA atua com intertravamentos</td><td>controlado</td></tr>"
     "</table>"
     "<p class='nota'>Avanço só com checklist 100% e critérios de Go/No-Go atendidos.</p>"),

    ("", "Status e recursos",
     "<ul>"
     "<li>✅ Sistema <b>completo e testado</b>: predição, diagnóstico, otimização, "
     "segurança, ingestão de dados reais, historização, dashboard e guia de comissionamento.</li>"
     "<li>⏳ Pendente apenas o que <b>depende da instalação</b>: conectar dados reais e calibrar.</li>"
     "</ul>"
     "<p><b>Recursos:</b> Modbus/TCP (ou OPC-UA) no FT2J · servidor local modesto (sem GPU, "
     "sem nuvem) · acesso à bilheteria e medidores · ~30 dias de sombra.</p>"),

    ("", "Riscos e mitigação",
     "<table>"
     "<tr><th>Risco</th><th>Mitigação</th></tr>"
     "<tr><td>IA recomendar algo indevido</td><td>PLC valida tudo; rejeita e segue sozinho</td></tr>"
     "<tr><td>IA indisponível</td><td>Watchdog → controle base automático</td></tr>"
     "<tr><td>Previsão imprecisa em situação nova</td><td>Salvaguarda usa modelo físico; baixa confiança não atua</td></tr>"
     "<tr><td>Sensor com defeito</td><td>Validação de faixa; bloqueio em modo seguro</td></tr>"
     "<tr><td>Falha elétrica na condensadora</td><td>Diagnóstico impede energizar a máquina</td></tr>"
     "</table>"),

    ("cta", "Decisão solicitada",
     "<p class='big'>Aprovar o início da <b>Etapa 1 — Sombra</b></p>"
     "<p class='sub'>Ligar a IA em modo <b>somente-observação</b> por ~30 dias para "
     "<b>quantificar os ganhos reais</b> — com <b>risco operacional nulo</b>.</p>"
     "<p class='sub2'>Base objetiva para decidir a evolução para operação assistida e automática.</p>"),
]


def _slides_html() -> str:
    out = []
    total = len(SLIDES)
    for i, (cls, titulo, corpo) in enumerate(SLIDES):
        klass = f"slide {cls}".strip()
        cabec = "" if cls in ("capa", "cta") else f"<h2>{titulo}</h2>"
        if cls in ("capa", "cta"):
            cabec = f"<h1>{titulo}</h1>"
        out.append(
            f'<section class="{klass}"><div class="inner">{cabec}'
            f'<div class="body">{corpo}</div></div>'
            f'<div class="pg">{i+1} / {total}</div></section>')
    return "".join(out)


def gerar_deck_html(gerado_em: Optional[str] = None) -> str:
    return _TEMPLATE.replace("{{SLIDES}}", _slides_html()) \
                    .replace("{{GERADO}}", gerado_em or "")


def gerar_deck(saida: str, gerado_em: Optional[str] = None) -> str:
    from pathlib import Path
    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    Path(saida).write_text(gerar_deck_html(gerado_em), encoding="utf-8")
    return saida


_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Apresentação — IA Supervisória HVAC</title>
<style>
 :root{--azul:#2563eb;--escuro:#0f172a;--texto:#1e293b;--cinza:#64748b}
 *{box-sizing:border-box} html,body{margin:0;height:100%}
 body{font-family:system-ui,Segoe UI,sans-serif;color:var(--texto);background:#0b1220}
 .slide{display:none;min-height:100vh;padding:6vh 8vw;background:#fff;
   flex-direction:column;justify-content:center;position:relative}
 .slide.active{display:flex}
 .inner{max-width:1000px;margin:0 auto;width:100%}
 h1{font-size:42px;line-height:1.15;margin:0 0 16px;color:var(--escuro)}
 h2{font-size:30px;margin:0 0 22px;color:var(--escuro);
   border-left:6px solid var(--azul);padding-left:14px}
 .body{font-size:21px;line-height:1.5}
 ul,ol{margin:0;padding-left:24px} li{margin:10px 0}
 ol.passos li{margin:12px 0}
 b{color:var(--escuro)}
 .box{background:#eff6ff;border:1px solid #bfdbfe;border-left:6px solid var(--azul);
   border-radius:10px;padding:18px 20px;font-size:22px;margin-top:18px}
 table{width:100%;border-collapse:collapse;font-size:19px;margin-top:6px}
 th,td{text-align:left;padding:10px 12px;border-bottom:1px solid #e2e8f0}
 th{color:var(--cinza);font-weight:600;font-size:15px;text-transform:uppercase;letter-spacing:.03em}
 .nota{font-size:16px;color:var(--cinza);margin-top:14px}
 /* capa e cta */
 .slide.capa,.slide.cta{background:var(--escuro);color:#fff}
 .slide.capa h1,.slide.cta h1{color:#fff;font-size:46px}
 .slide.capa .sub,.slide.cta .sub{font-size:24px;color:#cbd5e1;margin:8px 0}
 .slide.capa .sub2,.slide.cta .sub2{font-size:18px;color:#94a3b8}
 .slide.cta .big{font-size:30px;color:#fff;margin:0 0 10px}
 .slide.cta b{color:#93c5fd}
 .pg{position:absolute;bottom:18px;right:26px;font-size:13px;color:var(--cinza)}
 .slide.capa .pg,.slide.cta .pg{color:#475569}
 /* barra de progresso e dica */
 #bar{position:fixed;top:0;left:0;height:4px;background:var(--azul);width:0;
   transition:width .2s;z-index:10}
 #dica{position:fixed;bottom:10px;left:14px;font-size:11px;color:#94a3b8;z-index:10}
 @media print{
   .slide{display:flex !important;page-break-after:always;min-height:96vh}
   #bar,#dica{display:none}
 }
</style></head><body>
<div id="bar"></div>
{{SLIDES}}
<div id="dica">← → para navegar · clique avança · Ctrl+P salva em PDF · {{GERADO}}</div>
<script>
 var i=0, s=[].slice.call(document.querySelectorAll('.slide'));
 function show(n){i=Math.max(0,Math.min(s.length-1,n));
   s.forEach(function(el,k){el.classList.toggle('active',k===i);});
   document.getElementById('bar').style.width=((i+1)/s.length*100)+'%';}
 document.addEventListener('keydown',function(e){
   if(['ArrowRight',' ','PageDown'].indexOf(e.key)>=0){show(i+1);e.preventDefault();}
   if(['ArrowLeft','PageUp'].indexOf(e.key)>=0){show(i-1);e.preventDefault();}
   if(e.key==='Home')show(0); if(e.key==='End')show(s.length-1);});
 document.addEventListener('click',function(e){if(!e.target.closest('a'))show(i+1);});
 show(0);
</script>
</body></html>"""
