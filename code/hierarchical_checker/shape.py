from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal, Optional, Union

@dataclass
class PendingCount:
    target: str
    relation: Literal['at_most', 'exactly']
    n: int
    constraint_id: str
    min_forced: int = 0
ScopeKind = Literal['any', 'string', 'identifier', 'array', 'object', 'markdown', 'labeled']

@dataclass
class StringShape:
    kind: ScopeKind = 'string'
    length_min: Optional[int] = None
    length_max: Optional[int] = None
    prefix: Optional[str] = None
    suffix: Optional[str] = None
    end_phrase: Optional[str] = None
    required_substrings: list[str] = field(default_factory=list)
    forbidden_substrings: list[str] = field(default_factory=list)
    value_set: Optional[list[str]] = None
    case: Optional[Literal['upper', 'lower']] = None
    capital_word_freq_min: Optional[int] = None
    capital_word_freq_max: Optional[int] = None
    word_count_min: Optional[int] = None
    word_count_max: Optional[int] = None
    sentence_count_min: Optional[int] = None
    sentence_count_max: Optional[int] = None
    paragraph_count_min: Optional[int] = None
    paragraph_count_max: Optional[int] = None
    nth_paragraph_first_word: Optional[tuple[int, str]] = None
    keyword_frequency: dict[str, tuple[str, int]] = field(default_factory=dict)
    letter_frequency: dict[str, tuple[str, int]] = field(default_factory=dict)
    no_commas: bool = False
    wrapped_in_quotes: bool = False
    parent_kind: Optional[str] = None
    first_word_pinned: Optional[str] = None
    forbidden_letters: set[str] = field(default_factory=set)
    required_letters: set[str] = field(default_factory=set)
    pending_counts: dict[str, PendingCount] = field(default_factory=dict)
    has_title: bool = False
    bullet_list_n: Optional[int] = None
    section_marker: Optional[tuple[str, int]] = None
    highlights_n: Optional[int] = None
    postscript_marker: Optional[str] = None
    placeholders_n: Optional[int] = None
    two_responses: bool = False
    repeat_prompt: Optional[str] = None
    constrained_responses: Optional[list[str]] = None
    must_be_json: bool = False
    applied_constraints: set[str] = field(default_factory=set)
    is_root: bool = False
    forced_text_fragments: list[str] = field(default_factory=list)
    _tier4_plan: dict[str, int] = field(default_factory=dict)

@dataclass
class IdentifierShape:
    kind: ScopeKind = 'identifier'
    length_min: Optional[int] = None
    length_max: Optional[int] = None
    prefix: Optional[str] = None
    suffix: Optional[str] = None
    required_substrings: list[str] = field(default_factory=list)
    forbidden_substrings: list[str] = field(default_factory=list)
    value_set: Optional[list[str]] = None
    applied_constraints: set[str] = field(default_factory=set)

@dataclass
class ArrayShape:
    kind: ScopeKind = 'array'
    length_min: Optional[int] = None
    length_max: Optional[int] = None
    items_unique: bool = False
    element_shapes: dict[int, 'Shape'] = field(default_factory=dict)
    element_shape_all: Optional['Shape'] = None
    applied_constraints: set[str] = field(default_factory=set)

@dataclass
class ObjectShape:
    kind: ScopeKind = 'object'
    n_keys_min: Optional[int] = None
    n_keys_max: Optional[int] = None
    required_keys: list[str] = field(default_factory=list)
    forbidden_keys: list[str] = field(default_factory=list)
    value_shapes: dict[str, 'Shape'] = field(default_factory=dict)
    key_name_shape: Optional['Shape'] = None
    applied_constraints: set[str] = field(default_factory=set)

@dataclass
class MarkdownShape:
    kind: ScopeKind = 'markdown'
    heading_counts: dict[Optional[int], tuple[Optional[int], Optional[int]]] = field(default_factory=dict)
    required_headings: list[tuple[str, Optional[int]]] = field(default_factory=list)
    code_block_count_min: Optional[int] = None
    code_block_count_max: Optional[int] = None
    code_block_languages: list[str] = field(default_factory=list)
    table_count_min: Optional[int] = None
    table_count_max: Optional[int] = None
    section_shapes: dict[str, 'Shape'] = field(default_factory=dict)
    section_shape_all: Optional['Shape'] = None
    heading_text_shape: Optional['Shape'] = None
    code_block_shapes_indexed: dict[int, 'Shape'] = field(default_factory=dict)
    code_block_shapes_by_lang: dict[str, 'Shape'] = field(default_factory=dict)
    code_block_shape_all: Optional['Shape'] = None
    applied_constraints: set[str] = field(default_factory=set)
    is_root_markdown: bool = False
    heading_level: Optional[int] = None
    parent_heading_level: int = 0

@dataclass
class LabeledShape:
    kind: ScopeKind = 'labeled'
    required_labels: list[str] = field(default_factory=list)
    section_count_min: Optional[int] = None
    section_count_max: Optional[int] = None
    body_shapes: dict[str, 'Shape'] = field(default_factory=dict)
    body_shape_all: Optional['Shape'] = None
    label_name_shape: Optional['Shape'] = None
    applied_constraints: set[str] = field(default_factory=set)

@dataclass
class AnyShape:
    kind: ScopeKind = 'any'
    applied_constraints: set[str] = field(default_factory=set)
Shape = Union[StringShape, IdentifierShape, ArrayShape, ObjectShape, MarkdownShape, LabeledShape, AnyShape]

def new_shape(kind: ScopeKind, *, is_root: bool=False, parent_level: int=0, parent_kind: Optional[str]=None) -> Shape:
    if kind == 'string':
        s = StringShape()
        s.is_root = is_root
        s.parent_kind = parent_kind
        return s
    if kind == 'identifier':
        return IdentifierShape()
    if kind == 'array':
        return ArrayShape()
    if kind == 'object':
        return ObjectShape()
    if kind == 'markdown':
        m = MarkdownShape()
        m.is_root_markdown = is_root
        m.parent_heading_level = parent_level
        return m
    if kind == 'labeled':
        return LabeledShape()
    if kind == 'any':
        return AnyShape()
    raise ValueError(f'Unknown scope kind: {kind}')
