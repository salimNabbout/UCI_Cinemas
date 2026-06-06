"""
Adaptador Modbus/TCP → LeituraBruta (PLCInterface).

LÊ os registradores mapeados e monta `LeituraBruta`; ESCREVE apenas as tags AI_*
(recomendação). Nunca aciona saídas físicas — isso é do PLC.

Requer `pymodbus` (import preguiçoso: o módulo carrega mesmo sem a lib; o erro só
ocorre ao conectar). Sem hardware aqui, a lógica de decodificação e o mapeamento são
plenamente testáveis offline via `montar_leitura_de_tags` / `ingestion.mapping`.

Config esperada (no JSON de mapping):
  "modbus": {"host": "192.168.0.10", "port": 502, "unit": 1, "word_order": "big"}
  "registros":         { tag: {"address": int, "tipo": "float32|int16|uint16|coil", "escala": 1.0} }
  "registros_escrita": { AI_ENABLE: {"address": int, "tipo": "coil"}, AI_REC_STATE: {...}, ... }
"""

from __future__ import annotations

import struct
from typing import Dict

from common.schemas import ComandoSupervisorio, LeituraBruta
from ingestion.mapping import dict_para_leitura
from orchestrator.plc_interface import PLCInterface


def _decodar(tipo: str, regs, word_order: str = "big"):
    """Decodifica registros Modbus (lista de uint16) conforme o tipo."""
    if tipo == "coil":
        return bool(regs[0])
    if tipo in ("int16", "uint16"):
        v = regs[0]
        if tipo == "int16" and v >= 0x8000:
            v -= 0x10000
        return v
    if tipo == "float32":
        hi, lo = (regs[0], regs[1]) if word_order == "big" else (regs[1], regs[0])
        return struct.unpack(">f", struct.pack(">HH", hi, lo))[0]
    raise ValueError(f"tipo Modbus desconhecido: {tipo}")


def montar_leitura_de_tags(tags: Dict[str, object], mapping: dict,
                           timestamp: str) -> LeituraBruta:
    """Converte um dict {tag: valor_decodificado} em LeituraBruta (testável offline)."""
    return dict_para_leitura(tags, mapping, timestamp)


class ModbusPLC(PLCInterface):
    def __init__(self, mapping: dict, relogio=None):
        self.mapping = mapping
        self.cfg = mapping.get("modbus", {})
        self.registros = mapping.get("registros", {})
        self.registros_escrita = mapping.get("registros_escrita", {})
        self._relogio = relogio  # callable -> timestamp str (injetável p/ testes)
        self._client = None

    # ---- conexão (pymodbus, import preguiçoso) ----
    def _conectar(self):
        if self._client is not None:
            return self._client
        try:
            from pymodbus.client import ModbusTcpClient  # type: ignore
        except ImportError as e:
            raise RuntimeError("pymodbus não instalado: pip install pymodbus") from e
        self._client = ModbusTcpClient(self.cfg.get("host", "127.0.0.1"),
                                       port=self.cfg.get("port", 502))
        self._client.connect()
        return self._client

    def _agora(self) -> str:
        if self._relogio:
            return self._relogio()
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def ler(self) -> LeituraBruta:
        client = self._conectar()
        unit = self.cfg.get("unit", 1)
        word_order = self.cfg.get("word_order", "big")
        tags: Dict[str, object] = {}
        for tag, spec in self.registros.items():
            n = 2 if spec["tipo"] == "float32" else 1
            if spec["tipo"] == "coil":
                rr = client.read_coils(spec["address"], count=1, slave=unit)
                regs = rr.bits
            else:
                rr = client.read_holding_registers(spec["address"], count=n, slave=unit)
                regs = rr.registers
            valor = _decodar(spec["tipo"], regs, word_order)
            tags[tag] = valor * spec.get("escala", 1.0) if isinstance(valor, (int, float)) \
                and spec["tipo"] != "coil" else valor
        return montar_leitura_de_tags(tags, self.mapping, self._agora())

    def escrever_recomendacao(self, comando: ComandoSupervisorio) -> None:
        client = self._conectar()
        unit = self.cfg.get("unit", 1)
        dados = comando.model_dump()
        for campo, spec in self.registros_escrita.items():
            if campo not in dados:
                continue
            valor = dados[campo]
            if spec["tipo"] == "coil":
                client.write_coil(spec["address"], bool(valor), slave=unit)
            elif spec["tipo"] == "float32":
                hi, lo = struct.unpack(">HH", struct.pack(">f", float(valor)))
                client.write_registers(spec["address"], [hi, lo], slave=unit)
            else:
                client.write_register(spec["address"],
                                      int(valor) & 0xFFFF, slave=unit)

    def fechar(self):
        if self._client is not None:
            self._client.close()
            self._client = None
