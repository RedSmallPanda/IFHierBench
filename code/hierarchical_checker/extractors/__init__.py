from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

@dataclass
class ExtractResult:
    success: bool
    values: list[str] = field(default_factory=list)
    error: str | None = None

class Extractor(ABC):

    @abstractmethod
    def extract(self, text: str, **params: Any) -> ExtractResult:
        ...

def _kind_of(v: Any) -> str:
    if isinstance(v, bool):
        return 'boolean'
    if isinstance(v, dict):
        return 'object'
    if isinstance(v, list):
        return 'array'
    if isinstance(v, (int, float)):
        return 'number'
    if isinstance(v, str):
        return 'string'
    if v is None:
        return 'null'
    return type(v).__name__
_STRING_SURFACE_KINDS = frozenset({'string', 'identifier', 'markdown', 'labeled'})

def check_expected_kind(val: Any, expected: str | None) -> str | None:
    if not expected or expected == 'any':
        return None
    actual = _kind_of(val)
    if expected in _STRING_SURFACE_KINDS:
        if isinstance(val, str):
            return None
        return f'expected_kind={expected} but got {actual}'
    if expected == 'array':
        if isinstance(val, list):
            return None
        return f'expected_kind=array but got {actual}'
    if expected == 'object':
        if isinstance(val, dict):
            return None
        return f'expected_kind=object but got {actual}'
    return None
EXTRACTOR_REGISTRY: dict[str, Extractor] = {}

def register_extractor(ext_id: str, extractor: Extractor):
    EXTRACTOR_REGISTRY[ext_id] = extractor

def get_extractor_registry() -> dict[str, Extractor]:
    return dict(EXTRACTOR_REGISTRY)
from . import json_ext, list_ext, markdown_ext, labeled_ext, identity_ext
