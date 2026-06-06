"""
Interface com o PLC IDEC FT2J (camada de I/O).

A IA NÃO comanda saídas físicas. Esta interface apenas:
  - LÊ variáveis do PLC/medidores;
  - ESCREVE o bloco de RECOMENDAÇÃO supervisória (AI_*) em tags dedicadas.
O PLC, em sua lógica ladder/ST, decide aceitar ou rejeitar a recomendação e é o
único que aciona bobinas/contatores. Use um driver real (Modbus/TCP, OPC-UA,
etc.) implementando `PLCInterface`. `MockPLC` serve a testes e ao demo.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict

from common.schemas import ComandoSupervisorio, LeituraBruta


class PLCInterface(ABC):
    @abstractmethod
    def ler(self) -> LeituraBruta:
        """Lê o snapshot atual do PLC + medidores."""

    @abstractmethod
    def escrever_recomendacao(self, comando: ComandoSupervisorio) -> None:
        """Escreve APENAS as tags AI_* (recomendação). Nunca saídas físicas."""


class MockPLC(PLCInterface):
    """PLC simulado em memória para testes/demonstração."""

    def __init__(self, leitura: LeituraBruta):
        self._leitura = leitura
        self.ultimo_comando: Dict | None = None

    def ler(self) -> LeituraBruta:
        return self._leitura

    def set_leitura(self, leitura: LeituraBruta) -> None:
        self._leitura = leitura

    def escrever_recomendacao(self, comando: ComandoSupervisorio) -> None:
        # Em hardware real, aqui iria a escrita Modbus/OPC nas tags AI_*.
        self.ultimo_comando = comando.model_dump()
