"""
Adaptador OPC-UA → LeituraBruta (PLCInterface).

LÊ nós OPC-UA mapeados e monta `LeituraBruta`; ESCREVE apenas as tags AI_*.
Requer `asyncua` (import preguiçoso). A conversão de tags é reutilizada de
`ingestion.mapping` (testável offline).

Config esperada (no JSON de mapping):
  "opcua": {"endpoint": "opc.tcp://192.168.0.10:4840"}
  "nodes":         { tag: "ns=2;s=Sala1.TRet", ... }            # leitura
  "nodes_escrita": { AI_ENABLE: "ns=2;s=Sala1.AI_ENABLE", ... } # escrita
"""

from __future__ import annotations

from typing import Dict

from common.schemas import ComandoSupervisorio, LeituraBruta
from ingestion.mapping import dict_para_leitura
from orchestrator.plc_interface import PLCInterface


class OpcUaPLC(PLCInterface):
    def __init__(self, mapping: dict, relogio=None):
        self.mapping = mapping
        self.cfg = mapping.get("opcua", {})
        self.nodes = mapping.get("nodes", {})
        self.nodes_escrita = mapping.get("nodes_escrita", {})
        self._relogio = relogio
        self._client = None

    def _conectar(self):
        if self._client is not None:
            return self._client
        try:
            from asyncua.sync import Client  # type: ignore
        except ImportError as e:
            raise RuntimeError("asyncua não instalado: pip install asyncua") from e
        self._client = Client(self.cfg.get("endpoint", "opc.tcp://127.0.0.1:4840"))
        self._client.connect()
        return self._client

    def _agora(self) -> str:
        if self._relogio:
            return self._relogio()
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def ler(self) -> LeituraBruta:
        client = self._conectar()
        tags: Dict[str, object] = {}
        for tag, node_id in self.nodes.items():
            tags[tag] = client.get_node(node_id).read_value()
        return dict_para_leitura(tags, self.mapping, self._agora())

    def escrever_recomendacao(self, comando: ComandoSupervisorio) -> None:
        client = self._conectar()
        dados = comando.model_dump()
        for campo, node_id in self.nodes_escrita.items():
            if campo in dados:
                client.get_node(node_id).write_value(dados[campo])

    def fechar(self):
        if self._client is not None:
            self._client.disconnect()
            self._client = None
