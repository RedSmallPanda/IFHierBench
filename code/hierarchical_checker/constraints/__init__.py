from __future__ import annotations
import random
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Callable, Optional
from ..shape import Shape
CONSTRAINTS: dict[str, 'Constraint'] = {}

class Tier(IntEnum):
    EXCLUSIVE = 1
    GLOBAL = 2
    CONTENT = 3
    NUMERIC = 4

class SubTier(IntEnum):
    NONE = 0
    REQUIRED = 1
    FORBIDDEN = 2
    CASE = 3
    D1_COUNT_KW = 4
    D2_COUNT_LETTER = 5
    D3_CAP_WORD = 6

@dataclass
class Pools:
    words: list[str]
    keywords: list[str]
    identifiers: list[str]
    phrases: list[str]
    titles: list[str]
    used_keywords: set[str] = field(default_factory=set)
    used_identifiers: set[str] = field(default_factory=set)
    used_titles: set[str] = field(default_factory=set)
    title_reuse_counts: dict[str, int] = field(default_factory=dict)

class Constraint:
    id: str = ''
    scope_kinds: set[str] = set()
    templates: list[str] = []
    singleton_field: Optional[str] = None
    tier: Tier = Tier.CONTENT
    subtier: SubTier = SubTier.NONE

    def applicable(self, shape: Shape, param: Optional[dict]=None, siblings: Optional[list[dict]]=None) -> tuple[bool, str]:
        raise NotImplementedError

    def sample_param(self, shape: Shape, pools: Pools, rng: random.Random) -> dict:
        raise NotImplementedError

    def update(self, shape: Shape, param: dict) -> None:
        self.write_own(shape, param)
        self.record_implicit_bounds(shape, param)
        shape.applied_constraints.add(self.id)

    def write_own(self, shape: Shape, param: dict) -> None:
        return None

    def record_implicit_bounds(self, shape: Shape, param: dict) -> None:
        return None

    def render_nl(self, param: dict, alias: str, rng: random.Random) -> str:
        if not self.templates:
            return f'[no template for {self.id}]'
        tpl = rng.choice(self.templates)
        return tpl.format(alias=alias, **param)

    def commit_to_pools(self, pools: 'Pools', param: dict) -> None:
        return None

def register(c):
    if isinstance(c, type):
        inst = c()
        CONSTRAINTS[c.id] = inst
    else:
        CONSTRAINTS[c.id] = c
    return c

class UnfillableParam(Exception):
    pass
from . import string_constraints
from . import container_constraints
