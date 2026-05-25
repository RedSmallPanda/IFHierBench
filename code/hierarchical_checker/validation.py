from __future__ import annotations
from dataclasses import dataclass, field
from .core import ConstraintNode
_ANY_TEXT = ['text', 'identifier', 'md', 'labeled', 'any']
_PROSE = ['text', 'md', 'labeled', 'any']
_PRIMITIVE = ['text', 'identifier', 'number', 'boolean', 'any']
_FORMAT_MARKER = ['text', 'md', 'any']
_UNIVERSAL = ['any']
SEMANTIC_SCOPE: dict[str, list[str]] = {'struct.is_valid_json': ['any', 'text'], 'struct.json_has_keys': ['json', 'any'], 'struct.json_key_count': ['json', 'any'], 'struct.json_array_length': ['json', 'any'], 'struct.json_value_type': ['json', 'any'], 'struct.is_valid_list': ['any', 'text'], 'struct.list_item_count': ['list', 'any'], 'struct.list_items_unique': ['list', 'any'], 'struct.is_valid_markdown': ['any', 'text', 'md'], 'struct.markdown_heading_count': ['md', 'any'], 'struct.markdown_has_heading': ['md', 'any'], 'struct.markdown_has_code_block': ['md', 'any'], 'struct.has_labeled_sections': ['any', 'text', 'labeled'], 'struct.labeled_section_count': ['labeled', 'any'], 'prop.contains': _ANY_TEXT, 'prop.not_contains': _ANY_TEXT, 'prop.starts_with': _ANY_TEXT, 'prop.ends_with': _ANY_TEXT, 'prop.string_length': _ANY_TEXT, 'prop.value_in_set': _PRIMITIVE, 'prop.word_count': _PROSE, 'prop.numeric_range': ['number', 'any'], 'prop.value_is_type': _UNIVERSAL, 'prop.not_empty': _UNIVERSAL, 'ifeval.keyword': _PROSE, 'ifeval.forbidden_words': _PROSE, 'ifeval.keyword_frequency': _PROSE, 'ifeval.letter_frequency': _PROSE, 'ifeval.num_words': _PROSE, 'ifeval.num_sentences': _PROSE, 'ifeval.paragraph': _PROSE, 'ifeval.nth_paragraph_first_word': _PROSE, 'ifeval.capital_letters': _PROSE, 'ifeval.lowercase_letters': _PROSE, 'ifeval.capital_word_frequency': _PROSE, 'ifeval.comma': _PROSE, 'ifeval.quotation': ['text', 'any'], 'ifeval.end_checker': _PROSE, 'ifeval.title': _FORMAT_MARKER, 'ifeval.bullet_list': _FORMAT_MARKER, 'ifeval.section_checker': _FORMAT_MARKER, 'ifeval.highlight_section': _FORMAT_MARKER, 'ifeval.postscript': _FORMAT_MARKER, 'ifeval.placeholder': _FORMAT_MARKER, 'ifeval.two_responses': _UNIVERSAL, 'ifeval.repeat_prompt': _UNIVERSAL, 'ifeval.constrained_response': _UNIVERSAL, 'ifeval.json_format': ['any', 'text']}
_CTX_TO_SEMANTIC = {'json_object': 'json', 'json_array': 'json', 'json_string': 'text', 'json_number': 'number', 'json_boolean': 'boolean', 'json_null': 'null', 'list': 'list', 'markdown': 'md', 'labeled': 'labeled', 'text': 'text', 'identifier': 'identifier', 'number': 'number', 'boolean': 'boolean', 'unknown': 'any'}

def _map_ctx_scope(scope_type: str) -> str:
    return _CTX_TO_SEMANTIC.get(scope_type, 'any')
CHECKER_ESTABLISHES: dict[str, str] = {'struct.is_valid_json': 'json', 'struct.json_has_keys': 'json', 'struct.json_key_count': 'json', 'struct.json_array_length': 'json', 'struct.json_value_type': 'json', 'struct.is_valid_list': 'list', 'struct.list_item_count': 'list', 'struct.is_valid_markdown': 'md', 'struct.markdown_heading_count': 'md', 'struct.markdown_has_heading': 'md', 'struct.has_labeled_sections': 'labeled', 'struct.labeled_section_count': 'labeled', 'ifeval.json_format': 'json'}
EXTRACTOR_ESTABLISHES: dict[str, str] = {'json.parse': 'json', 'json.keys': 'json', 'json.values': 'json', 'json.key_names': 'identifier', 'list.parse': 'list', 'markdown.section': 'text', 'markdown.sections': 'text', 'markdown.headings': 'text', 'labeled.section': 'text', 'labeled.sections': 'text', 'labeled.labels': 'identifier'}

@dataclass
class ValidationError:
    node_id: str
    severity: str
    message: str

    def __str__(self) -> str:
        return f'[{self.severity.upper()}] {self.node_id}: {self.message}'

@dataclass
class GenerationContext:
    scope_type: str = 'unknown'
    declared_keys: list[str] | None = None
    declared_length: int | None = None
    declared_length_relation: str | None = None
    declared_labels: list[str] | None = None
    declared_headings: list[str] | None = None
    used_keys: set[str] = field(default_factory=set)
    used_indices: set[int] = field(default_factory=set)
    used_labels: set[str] = field(default_factory=set)

def _validate_node(node: ConstraintNode, ctx: GenerationContext, errors: list[ValidationError]) -> None:
    if node.extractor:
        _validate_extractor(node, ctx, errors)
    if node.checker:
        _validate_checker_self(node, errors)
    if node.checker:
        _check_semantic_scope(node, ctx, errors)
    child_ctx = _update_context(ctx, node)
    if len(node.children) > 1:
        _check_sibling_conflicts(node.children, errors)
        _check_sibling_semantic_agreement(node.children, errors)
    for child in node.children:
        _validate_node(child, child_ctx, errors)

def _is_universal(allowed: list[str]) -> bool:
    return allowed == ['any']

def _scope_after_extractor(ctx_scope: str, ext: str | None) -> str:
    if ext is None:
        return ctx_scope
    if ext == 'json.parse':
        return 'unknown'
    if ext in ('json.key', 'json.path', 'json.index', 'json.items'):
        return 'unknown'
    if ext == 'json.key_names':
        return 'identifier'
    if ext in ('json.keys', 'json.values'):
        return 'json_array'
    if ext == 'list.parse':
        return 'list'
    if ext in ('list.item', 'list.items'):
        return 'unknown'
    if ext in ('markdown.section', 'markdown.sections', 'markdown.headings'):
        return 'text'
    if ext in ('markdown.code_block', 'markdown.code_blocks'):
        return 'unknown'
    if ext in ('labeled.section', 'labeled.sections'):
        return 'text'
    if ext == 'labeled.labels':
        return 'identifier'
    return ctx_scope

def _check_semantic_scope(node: ConstraintNode, ctx: GenerationContext, errors: list[ValidationError]) -> None:
    allowed = SEMANTIC_SCOPE.get(node.checker)
    if allowed is None or not allowed:
        return
    if _is_universal(allowed):
        return
    sc = _scope_after_extractor(ctx.scope_type, node.extractor)
    eff = _map_ctx_scope(sc)
    if eff == 'any':
        if 'any' in allowed:
            return
        errors.append(ValidationError(node.id, 'error', f"semantic scope mismatch: checker '{node.checker}' needs a resolved scope (allowed: {allowed}), parent scope is 'any'"))
        return
    if eff not in allowed:
        errors.append(ValidationError(node.id, 'error', f"semantic scope mismatch: checker '{node.checker}' is not meaningful in scope='{eff}' (allowed: {allowed})"))

def _check_sibling_semantic_agreement(children: list[ConstraintNode], errors: list[ValidationError]) -> None:
    established: set[str] = set()
    establishing_ids: dict[str, str] = {}
    for child in children:
        s = None
        if child.checker and child.checker in CHECKER_ESTABLISHES:
            s = CHECKER_ESTABLISHES[child.checker]
        elif child.extractor and child.extractor in EXTRACTOR_ESTABLISHES:
            s = EXTRACTOR_ESTABLISHES[child.extractor]
        if s:
            established.add(s)
            establishing_ids.setdefault(s, child.id)
    if not established:
        return
    for child in children:
        if not child.checker:
            continue
        allowed = SEMANTIC_SCOPE.get(child.checker)
        if allowed is None or not allowed or _is_universal(allowed):
            continue
        for s in established:
            if s in allowed:
                continue
            if establishing_ids.get(s) == child.id:
                continue
            errors.append(ValidationError(child.id, 'error', f"sibling scope conflict: '{establishing_ids[s]}' establishes scope='{s}' but '{child.checker}' semantic_scope={allowed}"))
            break

def _validate_extractor(node: ConstraintNode, ctx: GenerationContext, errors: list[ValidationError]) -> None:
    ext = node.extractor
    params = node.extractor_params
    if ext == 'json.key':
        key = params.get('key', '')
        if ctx.declared_keys is not None and key not in ctx.declared_keys:
            errors.append(ValidationError(node.id, 'error', f"json.key references undeclared key '{key}' (declared: {ctx.declared_keys})"))
        if ctx.scope_type not in ('json_object', 'unknown'):
            errors.append(ValidationError(node.id, 'error', f'json.key used on non-object scope: {ctx.scope_type}'))
    elif ext == 'json.index':
        idx = params.get('index', 0)
        if ctx.declared_length is not None:
            if ctx.declared_length_relation in ('eq', 'at most') and idx >= ctx.declared_length:
                errors.append(ValidationError(node.id, 'error', f'json.index[{idx}] may be out of bounds (length {ctx.declared_length_relation} {ctx.declared_length})'))
        if ctx.scope_type not in ('json_array', 'unknown'):
            errors.append(ValidationError(node.id, 'error', f'json.index used on non-array scope: {ctx.scope_type}'))
    elif ext == 'json.items':
        if ctx.scope_type not in ('json_array', 'unknown'):
            errors.append(ValidationError(node.id, 'error', f'json.items used on non-array scope: {ctx.scope_type}'))
    elif ext == 'json.keys':
        if ctx.scope_type not in ('json_object', 'unknown'):
            errors.append(ValidationError(node.id, 'warning', f'json.keys used on non-object scope: {ctx.scope_type}'))
    elif ext == 'list.item':
        idx = params.get('index', 0)
        if ctx.declared_length is not None:
            if ctx.declared_length_relation in ('eq', 'at most') and idx >= ctx.declared_length:
                errors.append(ValidationError(node.id, 'error', f'list.item[{idx}] out of bounds (count {ctx.declared_length_relation} {ctx.declared_length})'))
    elif ext == 'labeled.section':
        label = params.get('label', '')
        if ctx.declared_labels is not None and label not in ctx.declared_labels:
            errors.append(ValidationError(node.id, 'error', f"labeled.section references undeclared label '{label}'"))
    elif ext == 'markdown.section':
        heading = params.get('heading', '')
        if ctx.declared_headings is not None and heading not in ctx.declared_headings:
            errors.append(ValidationError(node.id, 'warning', f"markdown.section references heading '{heading}' not established by ancestor"))

def _validate_checker_self(node: ConstraintNode, errors: list[ValidationError]) -> None:
    checker = node.checker
    params = node.checker_params
    if checker == 'prop.numeric_range':
        mn = params.get('min')
        mx = params.get('max')
        if mn is not None and mx is not None and (mn > mx):
            errors.append(ValidationError(node.id, 'error', f'numeric_range: min ({mn}) > max ({mx})'))
    elif checker == 'prop.string_length':
        mn = params.get('min')
        mx = params.get('max')
        if mn is not None and mx is not None and (mn > mx):
            errors.append(ValidationError(node.id, 'error', f'string_length: min ({mn}) > max ({mx})'))
    elif checker == 'struct.json_has_keys':
        keys = params.get('keys', [])
        if len(keys) != len(set(keys)):
            errors.append(ValidationError(node.id, 'error', f'json_has_keys: duplicate keys {keys}'))

def _update_context(ctx: GenerationContext, node: ConstraintNode) -> GenerationContext:
    new = GenerationContext(scope_type=ctx.scope_type, declared_keys=ctx.declared_keys, declared_length=ctx.declared_length, declared_length_relation=ctx.declared_length_relation, declared_labels=ctx.declared_labels, declared_headings=ctx.declared_headings, used_keys=set(ctx.used_keys), used_indices=set(ctx.used_indices), used_labels=set(ctx.used_labels))
    ext = node.extractor
    if ext == 'json.parse':
        allow_array = node.extractor_params.get('allow_array', True)
        new.scope_type = 'unknown'
        new.declared_keys = None
        new.declared_length = None
        new.declared_length_relation = None
    elif ext in ('json.key', 'json.path', 'json.index'):
        new.scope_type = 'unknown'
        new.declared_keys = None
        new.declared_length = None
        new.declared_length_relation = None
    elif ext == 'json.items':
        new.scope_type = 'unknown'
        new.declared_keys = None
        new.declared_length = None
    elif ext == 'json.key_names':
        new.scope_type = 'identifier'
        new.declared_keys = None
        new.declared_length = None
    elif ext == 'list.parse':
        new.scope_type = 'list'
    elif ext in ('list.item', 'list.items'):
        new.scope_type = 'unknown'
    elif ext in ('markdown.section', 'markdown.sections', 'markdown.headings'):
        new.scope_type = 'text'
    elif ext in ('markdown.code_block', 'markdown.code_blocks'):
        new.scope_type = 'unknown'
    elif ext in ('labeled.section', 'labeled.sections'):
        new.scope_type = 'text'
    elif ext == 'labeled.labels':
        new.scope_type = 'identifier'
    checker = node.checker
    params = node.checker_params
    if checker == 'struct.is_valid_json':
        allow_array = params.get('allow_array', True)
        if not allow_array:
            new.scope_type = 'json_object'
        elif new.scope_type == 'unknown':
            new.scope_type = 'json_object'
    elif checker == 'struct.json_has_keys':
        new.scope_type = 'json_object'
        new.declared_keys = params.get('keys', [])
    elif checker == 'struct.json_key_count':
        new.scope_type = 'json_object'
    elif checker == 'struct.json_array_length':
        new.scope_type = 'json_array'
        new.declared_length = params.get('count')
        new.declared_length_relation = params.get('relation', 'exactly')
    elif checker == 'struct.json_value_type':
        expected = params.get('expected_type', '').lower()
        type_map = {'string': 'json_string', 'str': 'json_string', 'number': 'json_number', 'int': 'json_number', 'float': 'json_number', 'integer': 'json_number', 'boolean': 'json_boolean', 'bool': 'json_boolean', 'array': 'json_array', 'list': 'json_array', 'object': 'json_object', 'dict': 'json_object', 'null': 'json_null', 'none': 'json_null'}
        new.scope_type = type_map.get(expected, 'unknown')
    elif checker == 'struct.is_valid_list':
        new.scope_type = 'list'
    elif checker == 'struct.list_item_count':
        new.scope_type = 'list'
        new.declared_length = params.get('count')
        new.declared_length_relation = params.get('relation', 'eq')
    elif checker == 'struct.has_labeled_sections':
        new.scope_type = 'labeled'
        new.declared_labels = params.get('labels', [])
    elif checker == 'struct.labeled_section_count':
        new.scope_type = 'labeled'
    elif checker == 'struct.is_valid_markdown':
        new.scope_type = 'markdown'
    elif checker == 'struct.markdown_has_heading':
        existing = list(new.declared_headings) if new.declared_headings else []
        headings_param = params.get('headings')
        if headings_param:
            for h in headings_param:
                if isinstance(h, (list, tuple)) and len(h) >= 1:
                    text = str(h[0])
                elif isinstance(h, dict):
                    text = str(h.get('text', ''))
                else:
                    text = ''
                if text and text not in existing:
                    existing.append(text)
        else:
            heading = params.get('heading_text', '')
            if heading and heading not in existing:
                existing.append(heading)
        if existing:
            new.declared_headings = existing
    return new

def _check_sibling_conflicts(children: list[ConstraintNode], errors: list[ValidationError]) -> None:
    checker_groups: dict[str, list[tuple[str, dict]]] = {}
    for child in children:
        if child.checker:
            checker_groups.setdefault(child.checker, []).append((child.id, child.checker_params))
    contains_strings = set()
    not_contains_strings = set()
    for (cid, params) in checker_groups.get('prop.contains', []):
        contains_strings.add(params.get('substring', '').lower())
    for (cid, params) in checker_groups.get('prop.not_contains', []):
        not_contains_strings.add(params.get('substring', '').lower())
    overlap = contains_strings & not_contains_strings
    if overlap:
        errors.append(ValidationError(children[0].id, 'error', f'Sibling conflict: contains AND not_contains same substring(s): {overlap}'))
    kw_set: set[str] = set()
    for (_, params) in checker_groups.get('ifeval.keyword', []):
        kw_set.update((w.lower() for w in params.get('keywords', [])))
    fw_set: set[str] = set()
    for (_, params) in checker_groups.get('ifeval.forbidden_words', []):
        fw_set.update((w.lower() for w in params.get('forbidden_words', [])))
    kw_overlap = kw_set & fw_set
    if kw_overlap:
        errors.append(ValidationError(children[0].id, 'error', f'Sibling conflict: keyword required AND forbidden: {kw_overlap}'))
    range_min: float | None = None
    range_max: float | None = None
    for (_, params) in checker_groups.get('prop.numeric_range', []):
        mn = params.get('min')
        mx = params.get('max')
        if mn is not None:
            range_min = max(range_min, mn) if range_min is not None else mn
        if mx is not None:
            range_max = min(range_max, mx) if range_max is not None else mx
    if range_min is not None and range_max is not None and (range_min > range_max):
        errors.append(ValidationError(children[0].id, 'error', f'Sibling conflict: numeric range empty [{range_min}, {range_max}]'))
    sl_min: int | None = None
    sl_max: int | None = None
    for (_, params) in checker_groups.get('prop.string_length', []):
        mn = params.get('min')
        mx = params.get('max')
        if mn is not None:
            sl_min = max(sl_min, mn) if sl_min is not None else mn
        if mx is not None:
            sl_max = min(sl_max, mx) if sl_max is not None else mx
    if sl_min is not None and sl_max is not None and (sl_min > sl_max):
        errors.append(ValidationError(children[0].id, 'error', f'Sibling conflict: string length empty [{sl_min}, {sl_max}]'))
    wc_min: float = 0
    wc_max: float = float('inf')
    for checker_id in ('prop.word_count', 'ifeval.num_words'):
        for (_, params) in checker_groups.get(checker_id, []):
            count = params.get('count', 0)
            rel = params.get('relation', 'exactly')
            if rel in ('at least', 'exactly'):
                wc_min = max(wc_min, count)
            if rel in ('at most', 'exactly'):
                wc_max = min(wc_max, count)
    if wc_min > wc_max:
        errors.append(ValidationError(children[0].id, 'error', f'Sibling conflict: word count impossible [{wc_min}, {wc_max}]'))
    for (_, has_keys_params) in checker_groups.get('struct.json_has_keys', []):
        if has_keys_params.get('exact'):
            n_keys = len(has_keys_params.get('keys', []))
            for (_, count_params) in checker_groups.get('struct.json_key_count', []):
                c = count_params.get('count', 0)
                rel = count_params.get('relation', 'eq').lower()
                if rel in ('eq', 'exactly') and c != n_keys:
                    errors.append(ValidationError(children[0].id, 'error', f'Sibling conflict: json_has_keys(exact) has {n_keys} keys but json_key_count expects {c}'))
