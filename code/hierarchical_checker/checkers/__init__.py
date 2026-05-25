from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any

class Checker(ABC):

    @abstractmethod
    def check(self, text: str, **params: Any) -> bool:
        ...
CHECKER_REGISTRY: dict[str, Checker] = {}

def register_checker(checker_id: str, checker: Checker):
    CHECKER_REGISTRY[checker_id] = checker

def get_checker_registry() -> dict[str, Checker]:
    return dict(CHECKER_REGISTRY)
from . import struct_checkers, prop_checkers, ifeval_wrappers
