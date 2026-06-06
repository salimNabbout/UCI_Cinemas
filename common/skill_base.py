"""
Contrato base para toda Skill: responsabilidade única, entrada validada,
saída JSON padronizada (modelo Pydantic). Nenhuma Skill, isoladamente, pode
emitir comando final ao PLC — isso é garantido por design: apenas o
Orquestrador consome o ComandoSupervisorio da Skill 06.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from pydantic import BaseModel

TIn = TypeVar("TIn", bound=BaseModel)
TOut = TypeVar("TOut", bound=BaseModel)


class Skill(ABC, Generic[TIn, TOut]):
    """Interface única de todas as Skills agenticas."""

    nome: str = "skill-base"
    versao: str = "0.1.0"

    @abstractmethod
    def run(self, entrada: TIn) -> TOut:
        """Executa a Skill e retorna a saída validada (modelo Pydantic)."""
        raise NotImplementedError
