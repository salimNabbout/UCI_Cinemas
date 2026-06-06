"""
Persistência / historização (§17 do spec).

Duas camadas de dados + auditoria de decisões:
  - `leituras_raw`   : amostras brutas (5–10 s) — todas as variáveis medidas + estado.
  - `agregados_1min` : agregações por minuto (média/mín/máx/desvio/energia/transições/
                       estado dominante/ocupação/fase/diagnósticos).
  - `decisoes`       : log auditável de cada SaidaFinal (comando AI_*, reason, explicação).

Implementação padrão: `SQLiteHistoriador` (stdlib, arquivo único, transacional).
Interface `Historiador` permite trocar por TimescaleDB/Influx no futuro.
"""

from .store import Historiador, SQLiteHistoriador, NullHistoriador

__all__ = ["Historiador", "SQLiteHistoriador", "NullHistoriador"]
