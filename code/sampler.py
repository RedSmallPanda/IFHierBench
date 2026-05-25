from __future__ import annotations
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
import yaml
from hierarchical_checker.constraints import CONSTRAINTS, Pools, SubTier, Tier, UnfillableParam
from hierarchical_checker.feasibility import TierResolveInfeasible, collect_total_headings, tier4_resolve
from hierarchical_checker.shape import AnyShape, ArrayShape, LabeledShape, MarkdownShape, ObjectShape, Shape, StringShape, new_shape
SPEC_PATH = Path(__file__).parent / 'format_spec.yaml'

@dataclass
class ConstraintNode:
    id: str
    description: str
    checker: Optional[str] = None
    checker_params: dict[str, Any] = field(default_factory=dict)
    extractor: Optional[str] = None
    extractor_params: dict[str, Any] = field(default_factory=dict)
    quantifier: Optional[str] = None
    children: list['ConstraintNode'] = field(default_factory=list)
GENRE_FORMATS = {'code_snippet': ['markdown'], 'qa_answer': ['string', 'markdown', 'json', 'labeled', 'list'], 'list_of_items': ['list', 'json', 'markdown', 'labeled'], 'product_description': ['json', 'markdown', 'labeled', 'list'], 'recipe': ['labeled', 'markdown', 'list', 'json'], 'tutorial': ['markdown', 'list', 'json', 'labeled'], 'essay': ['markdown', 'string', 'labeled', 'json', 'list'], 'email_or_letter': ['string', 'markdown', 'labeled'], 'data_record': ['json', 'labeled', 'markdown'], 'comparison': ['labeled', 'markdown', 'json', 'list'], 'creative_writing': ['string', 'markdown', 'labeled', 'json'], 'summary': ['string', 'list', 'markdown', 'json', 'labeled']}
_ROOT_FORMAT_NL: dict[str, list[str]] = {'string': [], 'json': ['Respond with a JSON object.'], 'markdown': ['Respond using Markdown formatting.'], 'list': ['Respond with a JSON array.', 'Format your entire response as a JSON array (parseable via json.loads).', 'Return a JSON array as your response.'], 'labeled': ['Structure your response with labeled sections, where each section starts with a label followed by a colon at the start of a line, such as "Topic:" or "**Background**:".']}
_ROOT_FORMAT_WEIGHTS: dict[str, float] = {'string': 0.05, 'json': 0.5, 'list': 0.35, 'markdown': 0.05, 'labeled': 0.05}
_ROOT_CHECKER: dict[str, Optional[str]] = {'string': None, 'json': 'struct.is_valid_json', 'markdown': 'struct.is_valid_markdown', 'list': 'struct.is_valid_list', 'labeled': None}
_CHECKER_ID_MAP: dict[str, Optional[str]] = {'string.repeat_prompt': 'ifeval.repeat_prompt', 'string.keyword': 'ifeval.keyword', 'string.keyword_frequency': 'ifeval.keyword_frequency', 'string.num_words': 'ifeval.num_words', 'string.num_sentences': 'ifeval.num_sentences', 'string.capital_letters': 'ifeval.capital_letters', 'string.lowercase_letters': 'ifeval.lowercase_letters', 'string.comma': 'ifeval.comma', 'string.quotation': 'ifeval.quotation', 'string.letter_frequency': 'ifeval.letter_frequency', 'string.capital_word_frequency': 'ifeval.capital_word_frequency', 'string.postscript': 'ifeval.postscript', 'string.end_checker': 'ifeval.end_checker', 'string.constrained_response': 'ifeval.constrained_response', 'string.two_responses': 'ifeval.two_responses', 'string.title': 'ifeval.title', 'string.bullet_list': 'ifeval.bullet_list', 'string.section_checker': 'ifeval.section_checker', 'string.highlight_section': 'ifeval.highlight_section', 'string.placeholder': 'ifeval.placeholder', 'string.nth_paragraph_first_word': 'ifeval.nth_paragraph_first_word', 'string.contains': 'ifeval.keyword', 'string.not_contains': 'ifeval.forbidden_words', 'string.starts_with': 'prop.starts_with', 'string.ends_with': 'prop.ends_with', 'string.string_length': 'prop.string_length', 'string.word_count': 'prop.word_count', 'string.value_in_set': 'prop.value_in_set', 'identifier.contains': 'prop.contains', 'identifier.ends_with': 'prop.ends_with', 'identifier.starts_with': 'prop.starts_with', 'identifier.string_length': 'prop.string_length', 'identifier.value_in_set': 'prop.value_in_set', 'markdown.has_code_block': 'struct.markdown_has_code_block', 'markdown.has_heading': 'struct.markdown_has_heading', 'markdown.heading_count': 'struct.markdown_heading_count', 'markdown.is_valid': 'struct.is_valid_markdown', 'json.has_keys': 'struct.json_has_keys', 'json.key_count': 'struct.json_key_count', 'json.is_valid': 'struct.is_valid_json', 'array.length': 'struct.json_array_length', 'list.items_unique': 'struct.list_items_unique', 'list.is_valid': 'struct.is_valid_list', 'labeled.section_count': 'struct.labeled_section_count', 'labeled.has_labels': 'struct.has_labeled_sections', 'array.elements_at': None}

def _translate_checker(sampler_id: str, root_fmt: Optional[str]=None) -> Optional[str]:
    if sampler_id in _CHECKER_ID_MAP:
        return _CHECKER_ID_MAP[sampler_id]
    return sampler_id
_END_PHRASES = ["That's all.", 'End of response.', 'See above.']

def _only_identifier_safe(pool: list) -> list[str]:
    out = []
    for w in pool or []:
        if isinstance(w, str) and w and (' ' not in w) and ('\t' not in w):
            out.append(w)
    return out
_KEYWORD_ALLOWED_RE = re.compile('[^A-Za-z0-9 ]')

def _sanitize_keyword_pool(raw: list) -> list[str]:

    def _norm(s: str) -> str:
        return ' '.join(s.split())
    clean: list[str] = []
    seen: set[str] = set()
    for w in raw or []:
        if not isinstance(w, str):
            continue
        if not _KEYWORD_ALLOWED_RE.search(w):
            n = _norm(w)
            if n and n not in seen:
                seen.add(n)
                clean.append(n)
    if clean:
        return clean
    for w in raw or []:
        if not isinstance(w, str):
            continue
        stripped = _KEYWORD_ALLOWED_RE.sub('', w)
        n = _norm(stripped)
        if n and n not in seen:
            seen.add(n)
            clean.append(n)
    return clean

def _build_pools(content_hints: Optional[dict]) -> Pools:
    ch = content_hints or {}
    keywords = ch.get('suggested_keywords')
    if not isinstance(keywords, list) or not keywords:
        raise ValueError('content_hints.suggested_keywords is required and must be a non-empty list. The sampler no longer falls back to a generic default pool — re-run the task extractor to populate keywords.')
    keywords = _sanitize_keyword_pool(keywords)
    if not keywords:
        raise ValueError('content_hints.suggested_keywords contained no usable terms after sanitisation (letters/digits/space only). Re-run the task extractor with cleaner output.')
    raw_ids: list[str] = []
    raw_ids.extend(ch.get('suggested_json_keys') or [])
    raw_ids.extend(ch.get('suggested_labels') or [])
    ids = _only_identifier_safe(raw_ids)
    titles_hint = ch.get('suggested_headings') or []
    titles = list(titles_hint) if isinstance(titles_hint, list) else []
    return Pools(words=list(keywords), keywords=list(keywords), identifiers=list(ids), phrases=list(_END_PHRASES), titles=titles)
_ANYSHAPE_WEIGHTS_DEFAULT: list[tuple[str, float]] = [('string', 0.1), ('object', 0.4), ('array', 0.2), ('markdown', 0.2), ('labeled', 0.1)]
_ANYSHAPE_WEIGHTS_BY_CONTEXT: dict[str, list[tuple[str, float]]] = {'identifier': [('identifier', 1.0)], 'md_section': [('string', 0.85), ('markdown', 0.15)], 'labeled_body': [('string', 0.85), ('markdown', 0.15)], 'array_item': [('string', 0.4), ('object', 0.3), ('array', 0.3)], 'code_block': [('string', 1.0)]}
_LEAF_KIND_AT_MAX_DEPTH = 'string'

def _resolve_anyshape_kind(rng: random.Random, context: str, force_leaf: bool=False) -> str:
    if force_leaf:
        return _LEAF_KIND_AT_MAX_DEPTH
    table = _ANYSHAPE_WEIGHTS_BY_CONTEXT.get(context) or _ANYSHAPE_WEIGHTS_DEFAULT
    kinds = [k for (k, _) in table]
    weights = [w for (_, w) in table]
    return rng.choices(kinds, weights=weights, k=1)[0]

def _inventory_child_scopes(shape: Shape, visited: set[int]) -> list[tuple[dict, AnyShape, str]]:
    out: list[tuple[dict, AnyShape, str]] = []

    def _add(sel: dict, a: Any, ctx: str) -> None:
        if isinstance(a, AnyShape) and id(a) not in visited:
            visited.add(id(a))
            out.append((sel, a, ctx))
    if isinstance(shape, ObjectShape):
        for (k, a) in list(shape.value_shapes.items()):
            _add({'key': k}, a, '')
        if shape.key_name_shape is not None:
            _add({'for_each_key_name': True}, shape.key_name_shape, 'identifier')
    elif isinstance(shape, ArrayShape):
        for (idx, a) in list(shape.element_shapes.items()):
            _add({'index': idx}, a, 'array_item')
        if shape.element_shape_all is not None:
            _add({'for_each': True}, shape.element_shape_all, 'array_item')
    elif isinstance(shape, MarkdownShape):
        for (h, a) in list(shape.section_shapes.items()):
            _add({'heading_text': h}, a, 'md_section')
        if shape.section_shape_all is not None:
            _add({'for_each_heading': True}, shape.section_shape_all, 'md_section')
        if shape.heading_text_shape is not None:
            _add({'for_each_heading_text': True}, shape.heading_text_shape, 'identifier')
        for (i, a) in list(shape.code_block_shapes_indexed.items()):
            _add({'code_block_index': i}, a, 'code_block')
        for (lang, a) in list(shape.code_block_shapes_by_lang.items()):
            _add({'code_block_language': lang}, a, 'code_block')
        if shape.code_block_shape_all is not None:
            _add({'for_each_code_block': True}, shape.code_block_shape_all, 'code_block')
    elif isinstance(shape, LabeledShape):
        for (lbl, a) in list(shape.body_shapes.items()):
            _add({'label': lbl}, a, 'labeled_body')
        if shape.body_shape_all is not None:
            _add({'for_each_body': True}, shape.body_shape_all, 'labeled_body')
        if shape.label_name_shape is not None:
            _add({'for_each_label': True}, shape.label_name_shape, 'identifier')
    return out

def _resolve_extractor(parent_kind: str, selector: dict) -> tuple[Optional[str], dict, Optional[str]]:
    if parent_kind == 'object':
        if 'key' in selector:
            return ('json.key', {'key': selector['key']}, None)
        if selector.get('for_each_key_name'):
            return ('json.key_names', {}, 'all')
    elif parent_kind == 'array':
        if 'index' in selector:
            return ('list.item', {'index': selector['index']}, None)
        if selector.get('for_each'):
            return ('list.items', {}, 'all')
    elif parent_kind == 'markdown':
        if 'heading_text' in selector:
            return ('markdown.section', {'heading': selector['heading_text']}, None)
        if selector.get('for_each_heading'):
            return ('markdown.sections', {}, 'all')
        if selector.get('for_each_heading_text'):
            return ('markdown.headings', {}, 'all')
        if 'code_block_index' in selector:
            return ('markdown.code_block', {'index': selector['code_block_index']}, None)
        if 'code_block_language' in selector:
            return ('markdown.code_blocks', {'language': selector['code_block_language']}, 'all')
        if selector.get('for_each_code_block'):
            return ('markdown.code_blocks', {}, 'all')
    elif parent_kind == 'labeled':
        if 'label' in selector:
            return ('labeled.section', {'label': selector['label']}, None)
        if selector.get('for_each_body'):
            return ('labeled.sections', {}, 'all')
        if selector.get('for_each_label'):
            return ('labeled.label_names', {}, 'all')
    return (None, {}, None)

class AliasCtx:

    def __init__(self) -> None:
        self._short_idx = 0
        self._used: set[str] = set()
        self._total_calls = 0

    def _unique(self, candidate: str, parent_alias: str | None=None) -> str:
        self._total_calls += 1
        if candidate not in self._used:
            self._used.add(candidate)
            return candidate
        if parent_alias and parent_alias not in candidate:
            qualified = f'{candidate} of {parent_alias}'
            if qualified not in self._used:
                self._used.add(qualified)
                return qualified
        i = 2
        while f'{candidate} (#{i})' in self._used:
            i += 1
        tagged = f'{candidate} (#{i})'
        self._used.add(tagged)
        return tagged

    def root(self, fmt_name: str) -> str:
        if fmt_name == 'json':
            cand = 'the response'
        elif fmt_name == 'list':
            cand = 'the list'
        else:
            cand = 'the response'
        return self._unique(cand)

    def child(self, parent_alias: str, parent_kind: str, selector: dict, depth: int) -> str:
        cand = self._natural_candidate(parent_alias, parent_kind, selector)
        return self._unique(cand, parent_alias=parent_alias)

    @staticmethod
    def _natural_candidate(parent_alias: str, parent_kind: str, selector: dict) -> str:
        if parent_kind == 'object':
            if 'key' in selector:
                return f"the value of key '{selector['key']}'"
            if selector.get('for_each_key_name'):
                return 'each key name'
        if parent_kind == 'array':
            if 'index' in selector:
                return f"item {selector['index'] + 1} of {parent_alias}"
            if selector.get('for_each'):
                return f'each item of {parent_alias}'
        if parent_kind == 'markdown':
            if 'heading_text' in selector:
                return f"the section under heading '{selector['heading_text']}'"
            if selector.get('for_each_heading'):
                return f'each section of {parent_alias}'
            if selector.get('for_each_heading_text'):
                return 'each heading text'
            if 'code_block_language' in selector:
                return f"each {selector['code_block_language']} code block"
            if 'code_block_index' in selector:
                return f"code block {selector['code_block_index'] + 1}"
            if selector.get('for_each_code_block'):
                return 'each code block'
        if parent_kind == 'labeled':
            if 'label' in selector:
                return f"the '{selector['label']}' section"
            if selector.get('for_each_body'):
                return 'each labeled section'
            if selector.get('for_each_label'):
                return 'each label name'
        return f'a sub-element of {parent_alias}'
_REL_SPACE = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}

def _phrase(rel: str) -> str:
    return _REL_SPACE.get(rel, rel)
_COUNT_REL_IDS = frozenset({'string.num_words', 'string.num_sentences', 'string.capital_word_frequency', 'array.length', 'json.key_count', 'labeled.section_count', 'markdown.heading_count', 'markdown.has_code_block'})
_FIXED_AT_LEAST_IDS = frozenset({'string.highlight_section', 'string.placeholder', 'string.section_checker'})
_FIXED_EXACTLY_IDS = frozenset({'string.bullet_list'})

def _to_checker_params(constraint_id: str, param: dict, shape_kind: str) -> dict:
    p = dict(param)
    if constraint_id == 'string.contains':
        return {'keywords': list(p.get('words', []))}
    if constraint_id == 'string.not_contains':
        return {'forbidden_words': list(p.get('words', []))}
    if constraint_id in ('string.keyword_frequency', 'string.letter_frequency'):
        return {'specs': list(p.get('specs', []))}
    if constraint_id == 'string.constrained_response':
        return {'responses': list(p.get('values', []))}
    if constraint_id == 'string.postscript':
        return {'postscript_marker': p['marker']}
    if constraint_id == 'string.nth_paragraph_first_word':
        return {'count': p['n'], 'nth_paragraph': p['nth_paragraph'], 'first_word': p['first_word']}
    if constraint_id in _FIXED_AT_LEAST_IDS:
        out = {'count': p['n'], 'relation': 'at least'}
        if constraint_id == 'string.section_checker':
            out['section_spliter'] = p['splitter']
        return out
    if constraint_id in _FIXED_EXACTLY_IDS:
        return {'count': p['n'], 'relation': 'exactly'}
    if constraint_id in _COUNT_REL_IDS:
        out = {'count': p['n'], 'relation': _phrase(p['rel'])}
        if constraint_id == 'markdown.heading_count' and p.get('level') is not None:
            out['level'] = p['level']
        if constraint_id == 'markdown.has_code_block' and p.get('language') is not None:
            out['language'] = p['language']
        return out
    out = dict(p)
    rel = out.get('relation')
    if isinstance(rel, str):
        out['relation'] = _phrase(rel)
    return out

def _replace_anyshape(parent: Shape, old: AnyShape, new: Shape, selector: dict) -> None:
    if isinstance(parent, ObjectShape):
        if 'key' in selector:
            parent.value_shapes[selector['key']] = new
        elif selector.get('for_each_key_name'):
            parent.key_name_shape = new
    elif isinstance(parent, ArrayShape):
        if 'index' in selector:
            parent.element_shapes[selector['index']] = new
        elif selector.get('for_each'):
            parent.element_shape_all = new
    elif isinstance(parent, MarkdownShape):
        if 'heading_text' in selector:
            parent.section_shapes[selector['heading_text']] = new
        elif selector.get('for_each_heading'):
            parent.section_shape_all = new
        elif selector.get('for_each_heading_text'):
            parent.heading_text_shape = new
        elif 'code_block_index' in selector:
            parent.code_block_shapes_indexed[selector['code_block_index']] = new
        elif 'code_block_language' in selector:
            parent.code_block_shapes_by_lang[selector['code_block_language']] = new
        elif selector.get('for_each_code_block'):
            parent.code_block_shape_all = new
    elif isinstance(parent, LabeledShape):
        if 'label' in selector:
            parent.body_shapes[selector['label']] = new
        elif selector.get('for_each_body'):
            parent.body_shape_all = new
        elif selector.get('for_each_label'):
            parent.label_name_shape = new

def _selector_key(sel: dict) -> str:
    if not sel:
        return 'any'
    k = next(iter(sel))
    v = sel[k]
    return f'{k}={v}' if v is not True else k
_MAX_UNFILLABLE_RETRIES = 5
_EXCLUSIVE_HIT_PROB = 0.05
_CONSTRAINT_INCLUDE_PROB = 0.5
_ROOT_EMPTY_RETRIES = 3
_LEAF_SCOPE_MAX_COMMITS_PRETIER4 = 4
_LEAF_SCOPE_MAX_COMMITS_TIER4 = 2
_LEAF_SCOPE_KINDS = {'string', 'identifier'}
_CONTAINER_FORCED_COMMIT = {'object': ['json.has_keys', 'json.key_count'], 'array': ['array.elements_at', 'array.length', 'list.items_unique'], 'markdown': ['markdown.has_heading'], 'labeled': ['labeled.has_labels', 'labeled.section_count']}

def _sample_scope(shape: Shape, alias: str, depth: int, pools: Pools, rng: random.Random, aliases: AliasCtx, budget_box: list[int], visited_anyshapes: set[int], max_depth: int, root_fmt: Optional[str]=None, parent_shape: Optional[Shape]=None, parent_selector: Optional[dict]=None) -> list[ConstraintNode]:
    nodes: list[ConstraintNode] = []
    last_tier_key: list[tuple[int, int]] = [(0, 0)]
    is_leaf_scope = shape.kind in _LEAF_SCOPE_KINDS or depth >= max_depth
    in_tier4_phase = [False]
    pretier4_commit_count = [0]

    def _try_commit_one(candidates: list) -> bool:
        if not candidates:
            return False
        local = list(candidates)
        rng.shuffle(local)
        for c in local:
            param = None
            for _ in range(_MAX_UNFILLABLE_RETRIES):
                try:
                    param = c.sample_param(shape, pools, rng)
                    break
                except UnfillableParam:
                    continue
            if param is None:
                continue
            (ok, _reason) = c.applicable(shape, param)
            if not ok:
                continue
            c.update(shape, param)
            c.commit_to_pools(pools, param)
            nl = c.render_nl(param, alias, rng)
            registered = _translate_checker(c.id, root_fmt=root_fmt)
            committed_node = ConstraintNode(id=f'{c.id}@d{depth}', description=nl, checker=registered, checker_params=_to_checker_params(c.id, param, shape.kind))
            nodes.append(committed_node)
            new_key = (int(c.tier), int(getattr(c, 'subtier', SubTier.NONE)))
            assert new_key >= last_tier_key[0], f"tier-monotonic violation in scope (kind={shape.kind}, depth={depth}): committed {c.id} with (tier={c.tier.name}, subtier={getattr(c, 'subtier', SubTier.NONE).name}) after a constraint with key {last_tier_key[0]}"
            last_tier_key[0] = new_key
            budget_box[0] -= 1
            if depth < max_depth and budget_box[0] > 0:
                spawned = _inventory_child_scopes(shape, visited_anyshapes)
                for (selector, any_shape, ctx_hint) in spawned:
                    if budget_box[0] <= 0:
                        break
                    child_subtree = _recurse_child(parent_shape=shape, parent_alias=alias, parent_depth=depth, selector=selector, any_shape=any_shape, ctx_hint=ctx_hint, pools=pools, rng=rng, aliases=aliases, budget_box=budget_box, visited_anyshapes=visited_anyshapes, max_depth=max_depth, root_fmt=root_fmt)
                    if child_subtree is not None:
                        committed_node.children.append(child_subtree)
            return True
        return False

    def _applicable_in(tier: Tier, subtier: Optional[SubTier]=None) -> list:
        out = []
        for c in CONSTRAINTS.values():
            if shape.kind not in c.scope_kinds:
                continue
            if c.tier != tier:
                continue
            if subtier is not None and c.subtier != subtier:
                continue
            try:
                (ok, _) = c.applicable(shape)
            except (AttributeError, TypeError):
                continue
            if ok:
                out.append(c)
        return out

    def _leaf_cap_reached() -> bool:
        if not is_leaf_scope:
            return False
        if in_tier4_phase[0]:
            tier4_committed = len(nodes) - pretier4_commit_count[0]
            return tier4_committed >= _LEAF_SCOPE_MAX_COMMITS_TIER4
        return len(nodes) >= _LEAF_SCOPE_MAX_COMMITS_PRETIER4

    def _gated_pass(candidates: list, prob: float) -> None:
        if not candidates or budget_box[0] <= 0:
            return
        local = list(candidates)
        rng.shuffle(local)
        for c in local:
            if budget_box[0] <= 0 or _leaf_cap_reached():
                return
            if rng.random() >= prob:
                continue
            try:
                (ok, _) = c.applicable(shape)
            except (AttributeError, TypeError):
                continue
            if not ok:
                continue
            _try_commit_one([c])
    if budget_box[0] > 0 and rng.random() < _EXCLUSIVE_HIT_PROB:
        cands = _applicable_in(Tier.EXCLUSIVE)
        if cands and _try_commit_one(cands):
            return nodes
    _gated_pass(_applicable_in(Tier.GLOBAL), _CONSTRAINT_INCLUDE_PROB)
    for st in (SubTier.REQUIRED, SubTier.FORBIDDEN, SubTier.CASE, SubTier.D1_COUNT_KW, SubTier.D2_COUNT_LETTER, SubTier.D3_CAP_WORD, SubTier.NONE):
        _gated_pass(_applicable_in(Tier.CONTENT, st), _CONSTRAINT_INCLUDE_PROB)
    if isinstance(shape, StringShape):
        try:
            tier4_resolve(shape)
        except TierResolveInfeasible as exc:
            raise AssertionError(f"tier4_resolve infeasible after Tier-3 commits at scope (kind={shape.kind}, depth={depth}): {exc}. This means a push-class constraint's sample_param failed to filter against PendingCount caps via push_breaks_pending — audit the missing push site.") from exc
    pretier4_commit_count[0] = len(nodes)
    in_tier4_phase[0] = True
    _gated_pass(_applicable_in(Tier.NUMERIC), _CONSTRAINT_INCLUDE_PROB)
    if not nodes and budget_box[0] > 0:
        chain = _CONTAINER_FORCED_COMMIT.get(shape.kind)
        if chain:
            for cid in chain:
                c = CONSTRAINTS.get(cid)
                if c is None or shape.kind not in c.scope_kinds:
                    continue
                try:
                    (ok, _) = c.applicable(shape)
                except (AttributeError, TypeError):
                    continue
                if not ok:
                    continue
                if _try_commit_one([c]):
                    break
    return nodes

def _recurse_child(*, parent_shape: Shape, parent_alias: str, parent_depth: int, selector: dict, any_shape: AnyShape, ctx_hint: str, pools: Pools, rng: random.Random, aliases: AliasCtx, budget_box: list[int], visited_anyshapes: set[int], max_depth: int, root_fmt: Optional[str]=None) -> Optional[ConstraintNode]:
    force_leaf = parent_depth + 1 >= max_depth
    kind = _resolve_anyshape_kind(rng, ctx_hint, force_leaf=force_leaf)
    parent_level = 0
    if kind == 'markdown' and isinstance(parent_shape, MarkdownShape):
        parent_level = parent_shape.heading_level or 0
    new_child = new_shape(kind, parent_level=parent_level, parent_kind=parent_shape.kind)
    _replace_anyshape(parent_shape, any_shape, new_child, selector)
    child_alias = aliases.child(parent_alias, parent_shape.kind, selector, depth=parent_depth + 1)
    (ext_id, ext_params, qtf) = _resolve_extractor(parent_shape.kind, selector)
    ext_params = dict(ext_params)
    ext_params['expected_kind'] = kind
    subtree_root = ConstraintNode(id=f'{parent_shape.kind}.{_selector_key(selector)}->{kind}@d{parent_depth + 1}', description=f'Sub-scope: {child_alias} (kind={kind})', checker=None, checker_params={}, extractor=ext_id, extractor_params=ext_params, quantifier=qtf)
    child_nodes = _sample_scope(new_child, child_alias, depth=parent_depth + 1, pools=pools, rng=rng, aliases=aliases, budget_box=budget_box, visited_anyshapes=visited_anyshapes, max_depth=max_depth, root_fmt=root_fmt, parent_shape=parent_shape, parent_selector=selector)
    subtree_root.children.extend(child_nodes)
    if not subtree_root.children:
        return None
    return subtree_root

class Sampler:

    def __init__(self, spec: dict | None=None, seed: int | None=None) -> None:
        self.spec = spec or {}
        self._rng = random.Random(seed)
        if seed is not None:
            random.seed(seed)

    def sample(self, fmt_name: str | None=None, max_depth: int=3, genre: str | None=None, content_hints: dict | None=None, task_text: str='', node_budget: int | None=None, allowed_formats: list[str] | None=None) -> tuple[ConstraintNode, str]:
        pools = _build_pools(content_hints)
        if fmt_name is None:
            if allowed_formats:
                allowed = list(allowed_formats)
            else:
                allowed = GENRE_FORMATS.get(genre, ['string', 'json', 'markdown', 'list', 'labeled'])
            allowed = [f for f in allowed if f in {'string', 'json', 'markdown', 'list', 'labeled'}]
            if not allowed:
                fmt_name = 'string'
            else:
                weights = [_ROOT_FORMAT_WEIGHTS[f] for f in allowed]
                fmt_name = self._rng.choices(allowed, weights=weights, k=1)[0]
        if fmt_name == 'list':
            root_kind = 'array'
        elif fmt_name == 'json':
            root_kind = 'object'
        elif fmt_name == 'markdown':
            root_kind = 'markdown'
        elif fmt_name == 'labeled':
            root_kind = 'labeled'
        else:
            root_kind = 'string'
        root_shape = new_shape(root_kind, is_root=True)
        budget = node_budget if node_budget is not None else 30
        budget_box = [budget]
        aliases = AliasCtx()
        root_alias = aliases.root(fmt_name)
        visited_anyshapes: set[int] = set()
        root_nl = self._render_root_nl(fmt_name)
        root_node = ConstraintNode(id=f'{fmt_name}@d0', description=root_nl or f'{fmt_name} root', checker=_ROOT_CHECKER.get(fmt_name), checker_params=self._root_params(fmt_name))
        child_nodes = _sample_scope(shape=root_shape, alias=root_alias, depth=0, pools=pools, rng=self._rng, aliases=aliases, budget_box=budget_box, visited_anyshapes=visited_anyshapes, max_depth=max_depth, root_fmt=fmt_name)
        for _ in range(_ROOT_EMPTY_RETRIES):
            if child_nodes:
                break
            child_nodes = _sample_scope(shape=root_shape, alias=root_alias, depth=0, pools=pools, rng=self._rng, aliases=aliases, budget_box=budget_box, visited_anyshapes=visited_anyshapes, max_depth=max_depth, root_fmt=fmt_name)
        root_node.children.extend(child_nodes)
        if isinstance(root_shape, MarkdownShape):
            total_h = collect_total_headings(root_shape)
            if total_h > 0:
                rel = self._rng.choice(['eq', 'at_least', 'at_most'])
                slack = self._rng.randint(1, 5)
                n = total_h + slack
                if rel == 'eq':
                    root_shape.heading_counts[None] = (n, n)
                elif rel == 'at_least':
                    root_shape.heading_counts[None] = (n, None)
                else:
                    root_shape.heading_counts[None] = (None, n)
                root_shape.applied_constraints.add('markdown.heading_count')
                phrase = _phrase(rel)
                hc_nl = f'{root_alias} must include {phrase} {n} headings.'
                hc_node = ConstraintNode(id=f'markdown.heading_count@d0', description=hc_nl, checker='struct.markdown_heading_count', checker_params={'count': n, 'relation': phrase})
                root_node.children.append(hc_node)
        if isinstance(root_shape, MarkdownShape) and self._rng.random() < 0.4:
            cb_langs = ['python', 'javascript', 'json', 'bash', 'sql']
            cb_lang = self._rng.choice(cb_langs)
            cb_rel = self._rng.choice(['eq', 'at_least', 'at_most'])
            cb_n = self._rng.randint(1, 3)
            cb_lo = cb_hi = None
            if cb_rel == 'eq':
                cb_lo = cb_hi = cb_n
            elif cb_rel == 'at_least':
                cb_lo = cb_n
            else:
                cb_hi = cb_n
            if cb_lo is not None:
                root_shape.code_block_count_min = cb_lo
            if cb_hi is not None:
                root_shape.code_block_count_max = cb_hi
            if cb_lang not in root_shape.code_block_languages:
                root_shape.code_block_languages.append(cb_lang)
            root_shape.applied_constraints.add('markdown.has_code_block')
            cb_phrase = _phrase(cb_rel)
            if cb_rel == 'at_least' and cb_n == 1:
                cb_nl = f'{root_alias} must contain at least one {cb_lang} code block. The code inside must not contain any comments.'
            else:
                cb_nl = f'{root_alias} should have {cb_phrase} {cb_n} {cb_lang} code block(s). Do not write any comments in the code.'
            cb_node = ConstraintNode(id='markdown.has_code_block@d0', description=cb_nl, checker='struct.markdown_has_code_block', checker_params={'count': cb_n, 'relation': cb_phrase, 'language': cb_lang})
            root_node.children.append(cb_node)
        lines: list[str] = []
        if root_nl:
            lines.append(root_nl)
        _collect_descriptions(root_node, lines, include_self=False)
        prompt = '\n'.join(lines)
        _inject_caller_context(root_node, task_text=task_text, prompt_text=prompt)
        self._last_alias_total = aliases._total_calls
        self._last_alias_unique = len(aliases._used)
        self._last_aliases = set(aliases._used)
        return (root_node, prompt)

    def _render_root_nl(self, fmt_name: str) -> Optional[str]:
        tpls = _ROOT_FORMAT_NL.get(fmt_name) or []
        if not tpls:
            return None
        return self._rng.choice(tpls)

    def _root_params(self, fmt_name: str) -> dict:
        return {}

def _inject_caller_context(root: ConstraintNode, task_text: str, prompt_text: str) -> None:
    target_prompt = task_text or prompt_text
    stack = [root]
    while stack:
        n = stack.pop()
        if n.checker == 'ifeval.repeat_prompt':
            n.checker_params = dict(n.checker_params)
            n.checker_params['prompt_to_repeat'] = target_prompt
        stack.extend(n.children)

def _collect_descriptions(node: ConstraintNode, out: list[str], include_self: bool=True) -> None:
    if include_self and node.description and (not node.description.startswith('Sub-scope:')):
        out.append(node.description)
    for c in node.children:
        _collect_descriptions(c, out, include_self=True)

def _print_tree(node: ConstraintNode, indent: int=0) -> None:
    prefix = '  ' * indent + '- '
    tag = node.checker or node.id
    params = f'  params={node.checker_params}' if node.checker_params else ''
    ext = f'  ext={node.extractor}({node.extractor_params})' if node.extractor else ''
    print(prefix + tag + params + ext)
    for c in node.children:
        _print_tree(c, indent + 1)

def main() -> None:
    spec = yaml.safe_load(SPEC_PATH.read_text()) if SPEC_PATH.exists() else {}
    for seed in [1, 7, 42]:
        print(f"\n{'=' * 72}\nseed={seed}\n{'=' * 72}")
        sampler = Sampler(spec, seed=seed)
        (tree, prompt) = sampler.sample(max_depth=3)
        print('\n--- PROMPT ---')
        print(prompt)
        print('\n--- TREE ---')
        _print_tree(tree)
if __name__ == '__main__':
    main()
