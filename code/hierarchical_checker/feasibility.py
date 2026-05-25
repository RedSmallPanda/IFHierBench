from __future__ import annotations
import math
import re
from pathlib import Path
from typing import Any, Iterable, Optional
import yaml
from .shape import Shape, StringShape, IdentifierShape, ArrayShape, MarkdownShape
from .constraint_conflicts import conflicts_with
from .sent_utils import count_sentences_punkt
_Ok = tuple[bool, str]

def string_length_residual(s: StringShape | IdentifierShape) -> Optional[int]:
    if s.length_max is None:
        return None
    consumed = 0
    consumed += len(s.prefix or '')
    consumed += len(s.suffix or '')
    if isinstance(s, StringShape):
        consumed += len(s.end_phrase or '')
        consumed += len(s.postscript_marker or '')
        for (word, (rel, n)) in s.keyword_frequency.items():
            if rel in ('eq', 'at_least'):
                consumed += len(word) * n
        if s.bullet_list_n:
            consumed += 10 * int(s.bullet_list_n)
        if s.section_marker:
            (spl, n_sec) = s.section_marker
            consumed += (len(spl) + 2) * int(n_sec)
        if s.capital_word_freq_min:
            consumed += AVG_CAP_WORD_CHARS * int(s.capital_word_freq_min)
        consumed += 9 * int(s.placeholders_n or 0)
        consumed += 6 * int(s.highlights_n or 0)
        if s.nth_paragraph_first_word:
            (_nth, _fw) = s.nth_paragraph_first_word
            consumed += len(_fw)
    consumed += sum((len(x) for x in s.required_substrings))
    return s.length_max - consumed

def pool_filter_nonempty(pool: list[str], predicate, min_n: int=1) -> _Ok:
    survivors = [w for w in pool if predicate(w)]
    if len(survivors) < min_n:
        return (False, f'pool has {len(survivors)} survivors, need {min_n}')
    return (True, '')

def default_pool_predicate_for_string(s: StringShape | IdentifierShape, residual: Optional[int]):
    forbidden = list(s.forbidden_substrings)
    case = getattr(s, 'case', None)

    def pred(w: str) -> bool:
        if residual is not None and len(w) > residual:
            return False
        for f in forbidden:
            if f and f in w:
                return False
        if case == 'upper' and w != w.upper():
            return False
        if case == 'lower' and w != w.lower():
            return False
        return True
    return pred
SINGLETON_GROUPS: dict[str, list[set[str]]] = {'string': [{'case'}], 'identifier': []}

def singleton_gate_ok(shape: Shape, field_name: str) -> _Ok:
    return (True, '')
_IMPL_PATH = Path(__file__).parent / 'shape_implications.yaml'
_impl_cache: Optional[dict] = None

def _load_implications() -> dict:
    global _impl_cache
    if _impl_cache is None:
        with _IMPL_PATH.open() as f:
            _impl_cache = yaml.safe_load(f)
    return _impl_cache

def implication_ok(shape: Shape, proposed_param: dict[str, Any]) -> _Ok:
    data = _load_implications()
    kind = shape.kind
    env_globals = {'len': len, 'float': float, 'set': set, 'any': any, 'all': all, 'sum': sum}
    for rule in data.get('rules', []):
        if rule.get('kind') != kind:
            continue
        local = {'s': shape, 'p': proposed_param}
        try:
            fires = bool(eval(rule['when'], env_globals, local))
        except Exception:
            continue
        if not fires:
            continue
        try:
            passes = bool(eval(rule['check'], env_globals, local))
        except Exception:
            continue
        if not passes:
            return (False, f"[{rule['id']}] {rule.get('reason', '')}")
    return (True, '')

def array_unique_pin_conflict(parent_shape: Shape, self_idx: int, proposed_pin: tuple[str, Any]) -> _Ok:
    if not isinstance(parent_shape, ArrayShape):
        return (True, '')
    (typ_p, val_p) = proposed_pin

    def _sib_pin(sib_shape):
        vs = getattr(sib_shape, 'value_set', None)
        if vs is not None:
            return ('value_in_set', tuple(vs))
        return None

    def _forces_same(a, b):
        (ta, va) = a
        (tb, vb) = b
        if ta == 'value_in_set' and tb == 'value_in_set':
            return len(va) == 1 and len(vb) == 1 and (va == vb)
        return False
    for (idx, sib) in parent_shape.element_shapes.items():
        if idx == self_idx:
            continue
        sp = _sib_pin(sib)
        if sp is None:
            continue
        if _forces_same(proposed_pin, sp):
            return (False, f'items_unique conflict: idx={self_idx} pin {proposed_pin} would equal idx={idx} pin {sp}')
    return (True, '')
EXCLUSIVE_CONSTRAINTS = {'string.two_responses', 'string.repeat_prompt', 'string.constrained_response'}

def applicable_chain(shape: Shape, *, constraint_id: str, scope_kinds: set[str], proposed_param: dict, singleton_field: Optional[str]=None, extra_checks: Iterable=()) -> _Ok:
    if shape.applied_constraints & EXCLUSIVE_CONSTRAINTS:
        if constraint_id not in EXCLUSIVE_CONSTRAINTS:
            return (False, 'scope locked by exclusive constraint')
    if shape.kind not in scope_kinds:
        return (False, f'kind {shape.kind} not in {scope_kinds}')
    if constraint_id in shape.applied_constraints:
        return (False, f'{constraint_id} already applied at this scope')
    reason = conflicts_with(constraint_id, shape.applied_constraints)
    if reason is not None:
        return (False, reason)
    if singleton_field:
        (ok, reason) = singleton_gate_ok(shape, singleton_field)
        if not ok:
            return (False, reason)
    for check in extra_checks:
        (ok, reason) = check(shape, proposed_param)
        if not ok:
            return (False, reason)
    (ok, reason) = implication_ok(shape, proposed_param)
    if not ok:
        return (False, reason)
    return (True, '')
CAPITAL_WORD_PENDING_TARGET = '__capital_word__'

class TierResolveInfeasible(Exception):
    pass

def count_forced_occurrences(shape: StringShape, target: str) -> int:
    if len(target) == 1:
        Ll = target.lower()
        n = 0
        for frag in shape.forced_text_fragments:
            n += frag.lower().count(Ll)
        return n
    return sum((frag.count(target) for frag in shape.forced_text_fragments))

def count_forced_capital_words(shape: StringShape) -> int:
    n = 0
    for frag in shape.forced_text_fragments:
        for w in re.findall('\\b\\w+\\b', frag):
            if w.isupper():
                n += 1
    if shape.capital_word_freq_min is not None:
        n = max(n, shape.capital_word_freq_min)
    return n

def push_breaks_pending(shape: Shape, fragments_to_push: list[str], extra_fragments: Optional[list[str]]=None) -> tuple[bool, str]:
    if not isinstance(shape, StringShape):
        return (False, '')
    if not shape.pending_counts:
        return (False, '')
    extra = extra_fragments or []
    for (target, pc) in shape.pending_counts.items():
        if pc.relation not in ('at_most', 'exactly'):
            continue
        if target == CAPITAL_WORD_PENDING_TARGET:
            current = count_forced_capital_words(shape)
            extra_delta = sum((sum((1 for w in re.findall('\\b\\w+\\b', f) if w.isupper())) for f in extra))
            push_delta = sum((sum((1 for w in re.findall('\\b\\w+\\b', f) if w.isupper())) for f in fragments_to_push))
        else:
            current = count_forced_occurrences(shape, target)
            if len(target) == 1:
                Ll = target.lower()
                extra_delta = sum((f.lower().count(Ll) for f in extra))
                push_delta = sum((f.lower().count(Ll) for f in fragments_to_push))
            else:
                extra_delta = sum((f.count(target) for f in extra))
                push_delta = sum((f.count(target) for f in fragments_to_push))
        total = current + extra_delta + push_delta
        if total > pc.n:
            return (True, f'pending[{target!r}] {current}+{extra_delta}+{push_delta}={total} > cap {pc.n}')
    return (False, '')

def collect_total_headings(shape: Shape) -> int:
    if not isinstance(shape, MarkdownShape):
        return 0
    n = len(shape.required_headings)
    for sub in shape.section_shapes.values():
        n += collect_total_headings(sub)
    return n

def tier4_resolve(shape: Shape) -> dict[str, tuple[Optional[int], Optional[int]]]:
    if not isinstance(shape, StringShape):
        return {}
    for (target, pc) in shape.pending_counts.items():
        if target == CAPITAL_WORD_PENDING_TARGET:
            pc.min_forced = count_forced_capital_words(shape)
        else:
            pc.min_forced = count_forced_occurrences(shape, target)
    for (target, pc) in shape.pending_counts.items():
        if pc.relation == 'at_most' and pc.n < pc.min_forced:
            raise TierResolveInfeasible(f'PendingCount[{target!r}]: at_most {pc.n} but min_forced={pc.min_forced}')
        if pc.relation == 'exactly' and pc.n < pc.min_forced:
            raise TierResolveInfeasible(f'PendingCount[{target!r}]: exactly {pc.n} but min_forced={pc.min_forced}')
    bounds = _propagate_bounds(shape)
    if bounds['char'][0] > (shape.length_min or 0):
        shape.length_min = bounds['char'][0]
    if bounds['char'][1] is not None and (shape.length_max is None or bounds['char'][1] < shape.length_max):
        shape.length_max = bounds['char'][1]
    if bounds['word'][0] > (shape.word_count_min or 0):
        shape.word_count_min = bounds['word'][0]
    if bounds['word'][1] is not None and (shape.word_count_max is None or bounds['word'][1] < shape.word_count_max):
        shape.word_count_max = bounds['word'][1]
    if bounds['sentence'][0] > (shape.sentence_count_min or 0):
        shape.sentence_count_min = bounds['sentence'][0]
    if bounds['sentence'][1] is not None and (shape.sentence_count_max is None or bounds['sentence'][1] < shape.sentence_count_max):
        shape.sentence_count_max = bounds['sentence'][1]
    if bounds['paragraph'][0] > (shape.paragraph_count_min or 0):
        shape.paragraph_count_min = bounds['paragraph'][0]
    if bounds['paragraph'][1] is not None and (shape.paragraph_count_max is None or bounds['paragraph'][1] < shape.paragraph_count_max):
        shape.paragraph_count_max = bounds['paragraph'][1]
    return {'length': (bounds['char'][0], bounds['char'][1]), 'word_count': (bounds['word'][0], bounds['word'][1]), 'sentence_count': (bounds['sentence'][0], bounds['sentence'][1]), 'paragraph_count': (bounds['paragraph'][0], bounds['paragraph'][1])}
DIM_ORDER = ('paragraph', 'sentence', 'word', 'char')
_TIER4_CORE_RATIO_RANGE: dict[tuple[str, str], tuple[int, int]] = {('paragraph', 'sentence'): (1, 8), ('sentence', 'word'): (3, 40), ('word', 'char'): (3, 8)}

def _build_ratio_ranges() -> dict[tuple[str, str], tuple[int, int]]:
    full: dict[tuple[str, str], tuple[int, int]] = dict(_TIER4_CORE_RATIO_RANGE)
    for (i, upper) in enumerate(DIM_ORDER):
        for j in range(i + 2, len(DIM_ORDER)):
            lower = DIM_ORDER[j]
            (lo, hi) = (1, 1)
            for k in range(i, j):
                (a, b) = _TIER4_CORE_RATIO_RANGE[DIM_ORDER[k], DIM_ORDER[k + 1]]
                lo *= a
                hi *= b
            full[upper, lower] = (lo, hi)
    return full
_TIER4_RATIOS_RANGE: dict[tuple[str, str], tuple[int, int]] = _build_ratio_ranges()
_TIER4_DEFAULT_SPREAD: dict[str, int] = {'paragraph': 5, 'sentence': 10, 'word': 50, 'char': 400}
AVG_CAP_WORD_CHARS = 7

def _tier4_floor(shape: StringShape, dim: str) -> int:
    if dim == 'paragraph':
        return max(shape.paragraph_count_min or 0, 1)
    if dim == 'sentence':
        floor = max(shape.sentence_count_min or 0, 1)
        forced_sents = 0
        if shape.end_phrase:
            forced_sents += count_sentences_punkt(shape.end_phrase)
        if shape.postscript_marker:
            forced_sents += count_sentences_punkt(shape.postscript_marker + ' note.')
        return max(floor, forced_sents)
    if dim == 'word':
        floor = max(shape.word_count_min or 0, 5)
        forced_words = sum((len(s.split()) for s in shape.required_substrings))
        for (w, (rel, n)) in shape.keyword_frequency.items():
            if rel in ('eq', 'at_least'):
                forced_words += len(w.split()) * n
        forced_words += shape.capital_word_freq_min or 0
        for fixed in (shape.prefix, shape.suffix, shape.end_phrase, shape.postscript_marker):
            if fixed:
                forced_words += len(fixed.split())
        if shape.bullet_list_n:
            forced_words += 2 * int(shape.bullet_list_n)
        if shape.section_marker:
            (_spl, n_sec) = shape.section_marker
            forced_words += int(n_sec) * max(1, len(_spl.split())) + 2
        forced_words += int(shape.placeholders_n or 0)
        forced_words += int(shape.highlights_n or 0)
        if shape.nth_paragraph_first_word:
            (_nth, _fw) = shape.nth_paragraph_first_word
            forced_words += len(_fw.split())
        return max(floor, forced_words)
    if dim == 'char':
        quoted_char = 2 if getattr(shape, 'wrapped_in_quotes', False) else 0
        floor = max(shape.length_min or 0, quoted_char)
        forced = sum((len(s) for s in shape.required_substrings))
        for fixed in (shape.prefix, shape.suffix, shape.end_phrase, shape.postscript_marker):
            if fixed:
                forced += len(fixed)
        for (w, (rel, n)) in shape.keyword_frequency.items():
            if rel in ('eq', 'at_least'):
                forced += len(w) * n
        forced += (shape.capital_word_freq_min or 0) * AVG_CAP_WORD_CHARS
        if shape.bullet_list_n:
            forced += 10 * int(shape.bullet_list_n)
        if shape.section_marker:
            (spl, n_sec) = shape.section_marker
            n = int(n_sec)
            forced += n * len(spl) + 2 * (n - 1) + 4 + 2
        forced += 9 * int(shape.placeholders_n or 0)
        forced += 6 * int(shape.highlights_n or 0)
        if shape.nth_paragraph_first_word:
            (_nth, _fw) = shape.nth_paragraph_first_word
            forced += len(_fw)
        return max(floor, forced)
    raise ValueError(f'unknown tier4 dim: {dim}')

def _tier4_ceiling(shape: StringShape, dim: str) -> Optional[int]:
    if dim == 'paragraph':
        return shape.paragraph_count_max
    if dim == 'sentence':
        return shape.sentence_count_max
    if dim == 'word':
        return shape.word_count_max
    if dim == 'char':
        return shape.length_max
    raise ValueError(f'unknown tier4 dim: {dim}')

def _propagate_bounds(shape: StringShape) -> dict[str, list]:
    bounds: dict[str, list] = {}
    for dim in DIM_ORDER:
        pinned = shape._tier4_plan.get(dim)
        if pinned is not None:
            bounds[dim] = [pinned, pinned]
        else:
            bounds[dim] = [_tier4_floor(shape, dim), _tier4_ceiling(shape, dim)]
    changed = True
    while changed:
        changed = False
        for ((upper, lower), (a, b)) in _TIER4_RATIOS_RANGE.items():
            (u_lo, u_hi) = bounds[upper]
            (l_lo, l_hi) = bounds[lower]
            if l_lo > 0 and b > 0:
                need = math.ceil(l_lo / b)
                if need > u_lo:
                    bounds[upper][0] = need
                    changed = True
            if l_hi is not None and a > 0:
                cap = l_hi // a
                if u_hi is None or cap < u_hi:
                    bounds[upper][1] = cap
                    changed = True
            if u_lo > 0 and a > 0:
                need = u_lo * a
                if need > l_lo:
                    bounds[lower][0] = need
                    changed = True
            if u_hi is not None and b > 0:
                cap = u_hi * b
                if l_hi is None or cap < l_hi:
                    bounds[lower][1] = cap
                    changed = True
    for (dim, (lo, hi)) in bounds.items():
        if hi is not None and lo > hi:
            raise TierResolveInfeasible(f'{dim} range collapsed under cross-pair propagation: lo={lo} > hi={hi}; final bounds={bounds}')
    return bounds

def tier4_pin(shape: Shape, dim: str, rng: Any) -> int:
    if not isinstance(shape, StringShape):
        raise TypeError(f'tier4_pin only supports StringShape, got {type(shape).__name__}')
    if dim in shape._tier4_plan:
        return shape._tier4_plan[dim]
    if dim not in DIM_ORDER:
        raise ValueError(f'unknown tier4 dim: {dim}')
    idx = DIM_ORDER.index(dim)
    bounds = _propagate_bounds(shape)
    (lo, hi) = bounds[dim]
    for later in DIM_ORDER[idx + 1:]:
        (later_lo, _later_hi) = bounds[later]
        if later_lo > 0:
            lo = max(lo, 1)
            break
    if hi is None:
        hi = lo + _TIER4_DEFAULT_SPREAD[dim]
    if lo > hi:
        raise TierResolveInfeasible(f'tier4_pin: {dim} envelope collapsed (lo={lo} > hi={hi}); pinned={dict(shape._tier4_plan)}')
    val = rng.randint(lo, hi)
    shape._tier4_plan[dim] = val
    return val
