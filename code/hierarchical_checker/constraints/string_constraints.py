from __future__ import annotations
import string as _pystring
from typing import Optional
from . import Constraint, SubTier, Tier, UnfillableParam, register
from ..shape import PendingCount, StringShape, IdentifierShape
from ..feasibility import applicable_chain, string_length_residual, default_pool_predicate_for_string, pool_filter_nonempty, tier4_pin, TierResolveInfeasible, count_forced_capital_words, push_breaks_pending

def _relation_to_minmax(rel: str, n: int) -> tuple[Optional[int], Optional[int]]:
    if rel == 'eq':
        return (n, n)
    if rel == 'at_least':
        return (n, None)
    if rel == 'at_most':
        return (None, n)
    raise ValueError(f'bad relation {rel}')

def _join_and(items: list[str]) -> str:
    if not items:
        return ''
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f'{items[0]} and {items[1]}'
    return ', '.join(items[:-1]) + f', and {items[-1]}'

def _times(n: int) -> str:
    return 'time' if n == 1 else 'times'

def _push_forced(shape, *texts: str) -> None:
    if not isinstance(shape, StringShape):
        return
    for t in texts:
        if t:
            shape.forced_text_fragments.append(t)

def _forbidden_present_in_forced(forbidden_word: str, forced_fragments: list[str]) -> bool:
    fw = forbidden_word.lower()
    return any((fw in f.lower() for f in forced_fragments if f))
_KW_REL_INF = 10 ** 9

def _kw_relation_range(rel: str, n: int) -> tuple[int, int]:
    r = (rel or '').lower().strip().replace(' ', '_')
    if r in ('at_least', 'ge', 'gte', '>='):
        return (n, _KW_REL_INF)
    if r in ('more_than', 'gt', '>'):
        return (n + 1, _KW_REL_INF)
    if r in ('exactly', 'eq', '=='):
        return (n, n)
    if r in ('at_most', 'le', 'lte', '<='):
        return (0, n)
    if r in ('less_than', 'lt', '<'):
        return (0, n - 1)
    raise ValueError(f'unknown keyword_frequency relation: {rel!r}')

def _kw_freq_pair_substring_infeasible(w1: str, rel1: str, n1: int, w2: str, rel2: str, n2: int) -> tuple[bool, str]:
    (a, b) = (w1.lower(), w2.lower())
    if a == b or not a or (not b):
        return (False, '')

    def _own_push(rel: str, n: int) -> int:
        return n if rel in ('at_least', 'eq') else 0
    if a in b:
        m = b.count(a)
        (outer_lo, _) = _kw_relation_range(rel2, n2)
        (_, inner_hi) = _kw_relation_range(rel1, n1)
        own_inner = _own_push(rel1, n1)
        if own_inner + m * outer_lo > inner_hi:
            return (True, f'substring conflict: {w2!r} {rel2} {n2} (forces {m * outer_lo} via {a!r} substrings) + {w1!r} {rel1} {n1} own pushes ({own_inner}) = {own_inner + m * outer_lo} > inner cap {inner_hi}')
    if b in a:
        m = a.count(b)
        (outer_lo, _) = _kw_relation_range(rel1, n1)
        (_, inner_hi) = _kw_relation_range(rel2, n2)
        own_inner = _own_push(rel2, n2)
        if own_inner + m * outer_lo > inner_hi:
            return (True, f'substring conflict: {w1!r} {rel1} {n1} (forces {m * outer_lo} via {b!r} substrings) + {w2!r} {rel2} {n2} own pushes ({own_inner}) = {own_inner + m * outer_lo} > inner cap {inner_hi}')
    return (False, '')

def _kw_freq_substring_check(shape, proposed_param) -> tuple[bool, str]:
    new_specs = list(proposed_param.get('frequency_specs') or [])
    if not new_specs:
        return (True, '')
    existing = []
    if hasattr(shape, 'keyword_frequency'):
        for (w, (rel, n)) in shape.keyword_frequency.items():
            existing.append((w, rel, int(n)))
    for (nw, nr, nn) in new_specs:
        nn = int(nn)
        for (ow, orl, on) in existing:
            (bad, why) = _kw_freq_pair_substring_infeasible(nw, nr, nn, ow, orl, on)
            if bad:
                return (False, why)
    for i in range(len(new_specs)):
        (wi, ri, ni) = (new_specs[i][0], new_specs[i][1], int(new_specs[i][2]))
        for j in range(i + 1, len(new_specs)):
            (wj, rj, nj) = (new_specs[j][0], new_specs[j][1], int(new_specs[j][2]))
            (bad, why) = _kw_freq_pair_substring_infeasible(wi, ri, ni, wj, rj, nj)
            if bad:
                return (False, why)
    return (True, '')

def _kw_freq_candidate_conflicts(candidate: str, forbidden_substrings: list[str], forced_fragments: list[str]) -> bool:
    cand_lc = candidate.lower()
    if any((fb.lower() in cand_lc for fb in forbidden_substrings if fb)):
        return True
    if any((cand_lc in f.lower() or f.lower() in cand_lc for f in forced_fragments if f)):
        return True
    return False

@register
class StringLength(Constraint):
    id = 'string.string_length'
    scope_kinds = {'string', 'identifier'}
    tier = Tier.NUMERIC
    templates = ['{alias} must be between {min} and {max} characters long.', 'Keep {alias} within {min}-{max} characters.', 'The length of {alias} must be between {min} and {max} characters.']
    singleton_field = 'length'

    def applicable(self, shape, param=None):
        param = param or {}
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'length_min': param.get('min'), 'length_max': param.get('max')}, singleton_field='length')

    def sample_param(self, shape, pools, rng):
        if not isinstance(shape, StringShape):
            existing_min = 0
            if isinstance(shape, IdentifierShape):
                existing_min += len(shape.prefix or '') + len(shape.suffix or '')
                existing_min += sum((len(x) for x in shape.required_substrings))
            floor = max(40, existing_min + 10)
            lo = rng.randint(floor, floor + 120)
            hi = lo + rng.randint(100, 500)
            return {'min': lo, 'max': hi}
        try:
            char = tier4_pin(shape, 'char', rng)
        except TierResolveInfeasible:
            raise UnfillableParam('tier4 char envelope infeasible')
        slack = rng.randint(80, 320)
        lo = char
        hi = char + slack
        return {'min': lo, 'max': hi}

    def update(self, shape, param):
        shape.length_min = param['min']
        shape.length_max = param['max']
        shape.applied_constraints.add(self.id)

@register
class ValueInSet(Constraint):
    id = 'string.value_in_set'
    scope_kinds = {'string', 'identifier'}
    tier = Tier.EXCLUSIVE
    templates = ['{alias} must be one of: {values_joined}.', 'Choose {alias} from {values_joined}.']
    singleton_field = 'value_set'

    def applicable(self, shape, param=None):
        if shape.value_set is not None:
            return (False, 'value_set already set')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={})

    def sample_param(self, shape, pools, rng):
        n = rng.randint(2, 4)
        values = rng.sample(pools.words, min(n, len(pools.words)))
        return {'values': values}

    def update(self, shape, param):
        shape.value_set = list(param['values'])
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        joined = ', '.join((f'"{v}"' for v in param['values']))
        tpl = rng.choice(self.templates)
        return tpl.format(alias=alias, values_joined=joined)

@register
class ContainsAll(Constraint):
    id = 'string.contains'
    scope_kinds = {'string', 'identifier'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ['{alias} must contain the text: {words_joined}.', 'Include {words_joined} somewhere in {alias}.', '{alias} is required to mention {words_joined}.', 'Make sure {alias} mentions {words_joined}.']

    def applicable(self, shape, param=None):
        residual = string_length_residual(shape) if isinstance(shape, (StringShape, IdentifierShape)) else None
        pred = default_pool_predicate_for_string(shape, residual)
        (ok, reason) = pool_filter_nonempty(getattr(shape, '_pool_hint', None) or [], pred, min_n=1)
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'substrings': (param or {}).get('words', [])})

    def sample_param(self, shape, pools, rng):
        residual = string_length_residual(shape) if isinstance(shape, (StringShape, IdentifierShape)) else None
        pred = default_pool_predicate_for_string(shape, residual)
        already = set(shape.required_substrings) | set(shape.forbidden_substrings) | pools.used_keywords
        target_n = rng.randint(1, 3)
        picked: list[str] = []
        budget = residual if residual is not None else 10000
        for w in rng.sample(pools.keywords, len(pools.keywords)):
            if len(picked) >= target_n:
                break
            if w in already or w in picked:
                continue
            if not pred(w):
                continue
            if len(w) > budget:
                continue
            (broken, _why) = push_breaks_pending(shape, [w], extra_fragments=picked)
            if broken:
                continue
            picked.append(w)
            budget -= len(w)
        if not picked:
            raise UnfillableParam('no contains words fit residual budget')
        return {'words': picked}

    def update(self, shape, param):
        shape.required_substrings.extend(param['words'])
        _push_forced(shape, *param['words'])
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        pools.used_keywords.update(param['words'])

    def render_nl(self, param, alias, rng):
        joined = _join_and([f'"{w}"' for w in param['words']])
        tpl = rng.choice(self.templates)
        return tpl.format(alias=alias, words_joined=joined)

@register
class NotContainsAll(Constraint):
    id = 'string.not_contains'
    scope_kinds = {'string', 'identifier'}
    tier = Tier.CONTENT
    subtier = SubTier.FORBIDDEN
    templates = ['{alias} must not contain any of: {words_joined}.', 'Do not include {words_joined} in {alias}.', 'Avoid the following words in {alias}: {words_joined}.', '{alias} should omit {words_joined}.']

    def applicable(self, shape, param=None):
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'forbidden': (param or {}).get('words', [])})

    def sample_param(self, shape, pools, rng):
        forced_fragments = list(shape.forced_text_fragments) if isinstance(shape, StringShape) else []
        already = set(shape.forbidden_substrings) | pools.used_keywords
        target_n = rng.randint(1, 3)
        picked: list[str] = []
        for w in rng.sample(pools.keywords, len(pools.keywords)):
            if len(picked) >= target_n:
                break
            if w in already or w in picked:
                continue
            if _forbidden_present_in_forced(w, forced_fragments):
                continue
            picked.append(w)
        if not picked:
            raise UnfillableParam('no words available for not_contains')
        return {'words': picked}

    def update(self, shape, param):
        shape.forbidden_substrings.extend(param['words'])
        if isinstance(shape, StringShape):
            for w in param['words']:
                if len(w) == 1:
                    shape.forbidden_letters.add(w.lower())
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        pools.used_keywords.update(param['words'])

    def render_nl(self, param, alias, rng):
        joined = _join_and([f'"{w}"' for w in param['words']])
        tpl = rng.choice(self.templates)
        return tpl.format(alias=alias, words_joined=joined)

@register
class StartsWith(Constraint):
    id = 'string.starts_with'
    scope_kinds = {'string', 'identifier'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ['{alias} must start with "{prefix}".', 'Begin {alias} with "{prefix}".']
    singleton_field = 'prefix'

    def applicable(self, shape, param=None):
        if shape.prefix is not None:
            return (False, 'prefix already set')
        proposed_prefix = (param or {}).get('prefix')
        if isinstance(shape, StringShape) and shape.first_word_pinned and proposed_prefix:
            first_word_of_prefix = proposed_prefix.split()[0] if proposed_prefix.split() else proposed_prefix
            if first_word_of_prefix != shape.first_word_pinned:
                return (False, "prefix's first word conflicts with first_word_pinned")
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'prefix': proposed_prefix}, singleton_field='prefix')

    def sample_param(self, shape, pools, rng):
        residual = string_length_residual(shape) if isinstance(shape, (StringShape, IdentifierShape)) else None
        pred = default_pool_predicate_for_string(shape, residual)
        candidates = [w for w in pools.keywords if pred(w) and w not in pools.used_keywords]
        if isinstance(shape, StringShape) and shape.first_word_pinned:
            candidates = [w for w in candidates if w.split() and w.split()[0] == shape.first_word_pinned]
        candidates = [w for w in candidates if not push_breaks_pending(shape, [w])[0]]
        if not candidates:
            raise UnfillableParam('no prefix word fits residual / first_word_pinned / pending caps')
        return {'prefix': rng.choice(candidates)}

    def update(self, shape, param):
        shape.prefix = param['prefix']
        if isinstance(shape, StringShape) and shape.first_word_pinned is None:
            tokens = param['prefix'].split()
            if tokens:
                shape.first_word_pinned = tokens[0]
        _push_forced(shape, param['prefix'])
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        pools.used_keywords.add(param['prefix'])

@register
class NumWords(Constraint):
    id = 'string.num_words'
    scope_kinds = {'string'}
    tier = Tier.NUMERIC
    templates = ['{alias} must contain {rel} {n} words.', 'Use {rel} {n} words in {alias}.', '{alias} should be {rel} {n} words long.']

    def applicable(self, shape, param=None):
        p = param or {}
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'word_count_min': p.get('word_count_min'), 'word_count_max': p.get('word_count_max')})

    def sample_param(self, shape, pools, rng):
        try:
            n = tier4_pin(shape, 'word', rng)
        except TierResolveInfeasible:
            raise UnfillableParam('tier4 word envelope infeasible')
        rel = rng.choice(['eq', 'at_least', 'at_most'])
        (lo, hi) = _relation_to_minmax(rel, n)
        return {'rel': rel, 'n': n, 'word_count_min': lo, 'word_count_max': hi}

    def update(self, shape, param):
        if param['word_count_min'] is not None:
            shape.word_count_min = param['word_count_min']
        if param['word_count_max'] is not None:
            shape.word_count_max = param['word_count_max']
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        return rng.choice(self.templates).format(alias=alias, rel=rel_map[param['rel']], n=param['n'])

@register
class NumSentences(Constraint):
    id = 'string.num_sentences'
    scope_kinds = {'string'}
    tier = Tier.NUMERIC
    templates = ['{alias} must contain {rel} {n} sentences.', '{alias} should have {rel} {n} sentences.']

    def applicable(self, shape, param=None):
        p = param or {}
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'sentence_count_min': p.get('sentence_count_min'), 'sentence_count_max': p.get('sentence_count_max')})

    def sample_param(self, shape, pools, rng):
        try:
            n = tier4_pin(shape, 'sentence', rng)
        except TierResolveInfeasible:
            raise UnfillableParam('tier4 sentence envelope infeasible')
        rel = rng.choice(['eq', 'at_least', 'at_most'])
        (lo, hi) = _relation_to_minmax(rel, n)
        return {'rel': rel, 'n': n, 'sentence_count_min': lo, 'sentence_count_max': hi}

    def update(self, shape, param):
        if param['sentence_count_min'] is not None:
            shape.sentence_count_min = param['sentence_count_min']
        if param['sentence_count_max'] is not None:
            shape.sentence_count_max = param['sentence_count_max']
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        return rng.choice(self.templates).format(alias=alias, rel=rel_map[param['rel']], n=param['n'])

@register
class NthParagraphFirstWord(Constraint):
    id = 'string.nth_paragraph_first_word'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ['{alias} must have exactly {n} paragraphs; the {nth_ord} paragraph must begin with the word "{first_word}".']

    def applicable(self, shape, param=None):
        n = (param or {}).get('n')
        proposed_nth = (param or {}).get('nth_paragraph')
        proposed_first_word = (param or {}).get('first_word')
        if isinstance(shape, StringShape) and shape.first_word_pinned and (proposed_nth == 1) and proposed_first_word and (proposed_first_word != shape.first_word_pinned):
            return (False, 'first_word conflicts with first_word_pinned')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'paragraph_count_min': n, 'paragraph_count_max': n})

    def sample_param(self, shape, pools, rng):
        n = rng.randint(2, 3)
        nth = rng.randint(1, n)
        banned = set(shape.forbidden_substrings)
        candidates = [w for w in pools.keywords if w not in banned and w not in pools.used_keywords and (' ' not in w) and ('\t' not in w)]
        if isinstance(shape, StringShape) and shape.first_word_pinned:
            if nth == 1:
                if shape.first_word_pinned in candidates:
                    return {'n': n, 'nth_paragraph': 1, 'first_word': shape.first_word_pinned}
                nth = rng.randint(2, n)
        if not candidates:
            raise UnfillableParam('no single-token keyword available for nth_paragraph_first_word')
        candidates = [w for w in candidates if not push_breaks_pending(shape, [w])[0]]
        if not candidates:
            raise UnfillableParam('no nth_paragraph_first_word candidate satisfies pending caps')
        word = rng.choice(candidates)
        return {'n': n, 'nth_paragraph': nth, 'first_word': word}

    def update(self, shape, param):
        n = param['n']
        shape.paragraph_count_min = n
        shape.paragraph_count_max = n
        shape.nth_paragraph_first_word = (param['nth_paragraph'], param['first_word'])
        if param['nth_paragraph'] == 1 and shape.first_word_pinned is None:
            shape.first_word_pinned = param['first_word']
        _push_forced(shape, param['first_word'])
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        pools.used_keywords.add(param['first_word'])

    def render_nl(self, param, alias, rng):
        ord_map = {1: 'first', 2: 'second', 3: 'third', 4: 'fourth', 5: 'fifth'}
        nth_ord = ord_map.get(param['nth_paragraph'], f"{param['nth_paragraph']}th")
        return self.templates[0].format(alias=alias, nth_ord=nth_ord, n=param['n'], first_word=param['first_word'])

@register
class KeywordFrequency(Constraint):
    id = 'string.keyword_frequency'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.D1_COUNT_KW
    templates = ['{alias} must satisfy the following word counts: {specs_joined}.', 'Ensure {alias} uses {specs_joined}.', 'Within {alias}, include {specs_joined}.', '{alias} should use {specs_joined}.', 'In {alias}, the following word counts must hold: {specs_joined}.']

    def applicable(self, shape, param=None):
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'frequency_specs': (param or {}).get('specs', [])}, extra_checks=(_kw_freq_substring_check,))

    def sample_param(self, shape, pools, rng):
        residual = string_length_residual(shape) or 10000
        already = set(shape.keyword_frequency) | pools.used_keywords
        forbidden = list(shape.forbidden_substrings)
        forced_fragments = list(shape.forced_text_fragments) if isinstance(shape, StringShape) else []
        existing_specs: list[tuple[str, str, int]] = [(w, rel, int(n)) for (w, (rel, n)) in shape.keyword_frequency.items()]
        target_n = rng.randint(1, 3)
        specs: list[tuple[str, str, int]] = []
        batch_pushes: list[str] = []
        for w in rng.sample(pools.keywords, len(pools.keywords)):
            if len(specs) >= target_n:
                break
            if w in already or any((w == s[0] for s in specs)):
                continue
            if _kw_freq_candidate_conflicts(w, forbidden, forced_fragments):
                continue
            rel = rng.choice(['eq', 'at_least', 'at_most'])
            freq = rng.randint(1, 5)
            min_cost = len(w) * freq if rel in ('eq', 'at_least') else 0
            if min_cost > residual:
                continue
            bad = False
            for (ow, orl, on) in existing_specs:
                if _kw_freq_pair_substring_infeasible(w, rel, freq, ow, orl, on)[0]:
                    bad = True
                    break
            if not bad:
                for (pw, prl, pn) in specs:
                    if _kw_freq_pair_substring_infeasible(w, rel, freq, pw, prl, pn)[0]:
                        bad = True
                        break
            if bad:
                continue
            spec_pushes = [w] * freq if rel in ('at_least', 'eq') else []
            if push_breaks_pending(shape, spec_pushes, extra_fragments=batch_pushes)[0]:
                continue
            residual -= min_cost
            specs.append((w, rel, freq))
            batch_pushes.extend(spec_pushes)
        if not specs:
            raise UnfillableParam('no frequency spec fits residual')
        return {'specs': specs}

    def update(self, shape, param):
        for (w, rel, n) in param['specs']:
            shape.keyword_frequency[w] = (rel, n)
            if rel == 'at_least':
                forced_chars = n * len(w)
                if shape.length_min is None or shape.length_min < forced_chars:
                    shape.length_min = forced_chars
                if shape.word_count_min is None or shape.word_count_min < n:
                    shape.word_count_min = n
            else:
                shape.pending_counts[w] = PendingCount(target=w, relation='exactly' if rel == 'eq' else 'at_most', n=n, constraint_id=self.id)
            if rel in ('at_least', 'eq'):
                for _ in range(n):
                    _push_forced(shape, w)
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        pools.used_keywords.update((w for (w, _, _) in param['specs']))

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        parts = [f'"{w}" {rel_map[rel]} {n} {_times(n)}' for (w, rel, n) in param['specs']]
        return rng.choice(self.templates).format(alias=alias, specs_joined=_join_and(parts))

@register
class LetterFrequency(Constraint):
    id = 'string.letter_frequency'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.D2_COUNT_LETTER
    templates = ['{alias} must contain the letters as specified: {specs_joined}.', 'In {alias}, include {specs_joined}.', '{alias} must use {specs_joined}.', 'Ensure {alias} uses {specs_joined}.']

    @staticmethod
    def _forced_letter_count(shape: 'StringShape', L: str) -> int:
        Ll = L.lower()
        n = 0
        for frag in shape.forced_text_fragments:
            n += frag.lower().count(Ll)
        return n

    def applicable(self, shape, param=None):
        if isinstance(shape, StringShape):
            specs = (param or {}).get('specs', [])
            for spec in specs:
                if not isinstance(spec, (list, tuple)) or len(spec) < 3:
                    continue
                (L, rel, n) = (spec[0], spec[1], spec[2])
                if L and L in shape.forbidden_letters:
                    return (False, f'letter {L!r} already forbidden by not_contains')
                if rel in ('at_most', 'eq'):
                    forced = self._forced_letter_count(shape, L)
                    if n < forced:
                        return (False, f'letter_frequency {L!r} {rel} {n} conflicts with forced floor {forced} from required text / keywords')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'letter_frequency_specs': (param or {}).get('specs', [])})

    def sample_param(self, shape, pools, rng):
        forbidden = shape.forbidden_letters if isinstance(shape, StringShape) else set()
        available = [L for L in _pystring.ascii_lowercase if L not in forbidden]
        if not available:
            raise UnfillableParam('no letters available — all forbidden')
        target_n = min(rng.randint(1, 2), len(available))
        letters = rng.sample(available, target_n)
        specs: list[tuple[str, str, int]] = []
        for L in letters:
            rel = rng.choice(['at_least', 'at_most'])
            forced = self._forced_letter_count(shape, L) if isinstance(shape, StringShape) else 0
            if rel == 'at_most':
                lo = forced
                hi = forced + 20
                freq = rng.randint(lo, hi) if hi >= lo else lo
                if freq < forced:
                    freq = forced
            else:
                freq = rng.randint(1, 5)
            specs.append((L, rel, freq))
        return {'specs': specs}

    def update(self, shape, param):
        for (L, rel, n) in param['specs']:
            shape.letter_frequency[L] = (rel, n)
            if rel == 'at_least':
                shape.required_letters.add(L)
                if shape.length_min is None or shape.length_min < n:
                    shape.length_min = n
            else:
                shape.pending_counts[L] = PendingCount(target=L, relation='exactly' if rel == 'eq' else 'at_most', n=n, constraint_id=self.id)
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        parts = [f"'{L}' {rel_map[rel]} {n} {_times(n)}" for (L, rel, n) in param['specs']]
        return rng.choice(self.templates).format(alias=alias, specs_joined=_join_and(parts))

@register
class CapitalLetters(Constraint):
    id = 'string.capital_letters'
    scope_kinds = {'string'}
    tier = Tier.EXCLUSIVE
    templates = ['{alias} must be entirely in capital letters.', 'Write {alias} in ALL CAPS.']
    singleton_field = 'case'

    def applicable(self, shape, param=None):
        if shape.case is not None:
            return (False, 'case already set')
        if 'string.capital_word_frequency' in shape.applied_constraints:
            return (False, 'mutex with capital_word_frequency')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'case': 'upper'}, singleton_field='case')

    def sample_param(self, shape, pools, rng):
        return {}

    def update(self, shape, param):
        shape.case = 'upper'
        shape.applied_constraints.add(self.id)

@register
class LowercaseLetters(Constraint):
    id = 'string.lowercase_letters'
    scope_kinds = {'string'}
    tier = Tier.EXCLUSIVE
    templates = ['{alias} must be entirely in lowercase.', 'Write {alias} in lowercase only.']
    singleton_field = 'case'

    def applicable(self, shape, param=None):
        if shape.case is not None:
            return (False, 'case already set')
        if 'string.capital_word_frequency' in shape.applied_constraints:
            return (False, 'mutex with capital_word_frequency')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'case': 'lower'}, singleton_field='case')

    def sample_param(self, shape, pools, rng):
        return {}

    def update(self, shape, param):
        shape.case = 'lower'
        shape.applied_constraints.add(self.id)

@register
class CapitalWordFrequency(Constraint):
    id = 'string.capital_word_frequency'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.D3_CAP_WORD
    PENDING_TARGET = '__capital_word__'
    templates = ['{alias} must contain {rel} {n} fully capitalized words.']

    def applicable(self, shape, param=None):
        if shape.case is not None:
            return (False, 'capital_word_frequency incompatible with global case')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={})

    def sample_param(self, shape, pools, rng):
        floor = count_forced_capital_words(shape) if isinstance(shape, StringShape) else 0
        if floor >= 5:
            rel = 'at_least'
            n = rng.randint(1, min(5, floor))
        else:
            rel = rng.choice(['at_least', 'at_most'])
            if rel == 'at_most':
                lo = max(1, floor)
                hi = max(lo, 5)
                n = rng.randint(lo, hi)
            else:
                n = rng.randint(1, 5)
        return {'rel': rel, 'n': n}

    def update(self, shape, param):
        n = param['n']
        if param['rel'] == 'at_least':
            shape.capital_word_freq_min = n
            if shape.word_count_min is None or shape.word_count_min < n:
                shape.word_count_min = n
        else:
            shape.capital_word_freq_max = n
            shape.pending_counts[self.PENDING_TARGET] = PendingCount(target=self.PENDING_TARGET, relation='at_most', n=n, constraint_id=self.id)
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'at_least': 'at least', 'at_most': 'at most'}
        return self.templates[0].format(alias=alias, rel=rel_map[param['rel']], n=param['n'])

@register
class Comma(Constraint):
    id = 'string.comma'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.FORBIDDEN
    singleton_field = 'no_commas'
    templates = ['{alias} must not contain any commas.', 'Do not use commas in {alias}.']

    def applicable(self, shape, param=None):
        if isinstance(shape, StringShape):
            for s in shape.required_substrings:
                if ',' in s:
                    return (False, 'required_substring contains comma')
            for fixed in (shape.prefix, shape.suffix, shape.end_phrase, shape.postscript_marker):
                if fixed and ',' in fixed:
                    return (False, 'fixed prefix/suffix/end/postscript contains comma')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'no_commas': True})

    def sample_param(self, shape, pools, rng):
        return {}

    def update(self, shape, param):
        shape.no_commas = True
        shape.applied_constraints.add(self.id)

@register
class Quotation(Constraint):
    id = 'string.quotation'
    scope_kinds = {'string'}
    tier = Tier.GLOBAL
    singleton_field = 'wrapped_in_quotes'
    templates = ['{alias} must be wrapped entirely in double quotes.', 'Enclose {alias} in double quotes.']

    def applicable(self, shape, param=None):
        if shape.parent_kind in ('object', 'array'):
            return (False, 'quotation not applicable under json/list parent')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'wrapped_in_quotes': True})

    def sample_param(self, shape, pools, rng):
        return {}

    def update(self, shape, param):
        shape.wrapped_in_quotes = True
        shape.applied_constraints.add(self.id)

@register
class EndChecker(Constraint):
    id = 'string.end_checker'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ['{alias} must end with the exact phrase "{end_phrase}". No other words or characters should follow this phrase.']
    singleton_field = 'end_phrase'

    def applicable(self, shape, param=None):
        if shape.end_phrase is not None:
            return (False, 'end_phrase already set')
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'end_phrase': (param or {}).get('end_phrase')}, singleton_field='end_phrase')

    def sample_param(self, shape, pools, rng):
        residual = string_length_residual(shape) or 10000
        candidates = [p for p in pools.phrases if len(p) <= residual]
        candidates = [p for p in candidates if not push_breaks_pending(shape, [p])[0]]
        if not candidates:
            raise UnfillableParam('no end phrase fits residual / pending caps')
        return {'end_phrase': rng.choice(candidates)}

    def update(self, shape, param):
        shape.end_phrase = param['end_phrase']
        _push_forced(shape, param['end_phrase'])
        shape.applied_constraints.add(self.id)

def _root_only_applicable(shape, constraint_id: str, scope_kinds: set[str], flag_field: str):
    if not isinstance(shape, StringShape):
        return (False, 'root-only constraint only on StringShape')
    if not shape.is_root:
        return (False, 'not root scope')
    return applicable_chain(shape, constraint_id=constraint_id, scope_kinds=scope_kinds, proposed_param={flag_field: True})

@register
class Title(Constraint):
    id = 'string.title'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ['{alias} must include the title <<{title_text}>> wrapped in double angle brackets.', 'Begin {alias} with the heading <<{title_text}>>.']

    def applicable(self, shape, param=None):
        return _root_only_applicable(shape, self.id, self.scope_kinds, 'has_title')

    def sample_param(self, shape, pools, rng):
        candidates = [t for t in pools.titles if t not in pools.used_titles]
        candidates = [t for t in candidates if not push_breaks_pending(shape, [f'<<{t}>>'])[0]]
        if not candidates:
            raise UnfillableParam('title pool empty / pending caps')
        return {'title_text': rng.choice(candidates)}

    def update(self, shape, param):
        shape.has_title = True
        wrapped = f"<<{param['title_text']}>>"
        if wrapped not in shape.required_substrings:
            shape.required_substrings.append(wrapped)
        _push_forced(shape, wrapped)
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        pools.used_titles.add(param['title_text'])

@register
class BulletList(Constraint):
    id = 'string.bullet_list'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ['{alias} must contain exactly {n} bullet points (using * or -).']

    def applicable(self, shape, param=None):
        return _root_only_applicable(shape, self.id, self.scope_kinds, 'bullet_list_n')

    def sample_param(self, shape, pools, rng):
        return {'n': rng.randint(2, 6)}

    def update(self, shape, param):
        n = param['n']
        shape.bullet_list_n = n
        if shape.word_count_min is None or shape.word_count_min < n:
            shape.word_count_min = n
        char_floor = 3 * n
        if shape.length_min is None or shape.length_min < char_floor:
            shape.length_min = char_floor
        shape.applied_constraints.add(self.id)

@register
class SectionChecker(Constraint):
    id = 'string.section_checker'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ["{alias} must have {n} sections. Mark the beginning of each section with '{splitter}'."]

    def applicable(self, shape, param=None):
        return _root_only_applicable(shape, self.id, self.scope_kinds, 'section_marker')

    def sample_param(self, shape, pools, rng):
        splitters = ['SECTION', '---', '===']
        viable: list[tuple[str, int]] = []
        for s in splitters:
            for n in range(2, 6):
                if not push_breaks_pending(shape, [s] * n)[0]:
                    viable.append((s, n))
        if not viable:
            raise UnfillableParam('no (splitter, n) satisfies pending caps')
        (splitter, n) = rng.choice(viable)
        return {'splitter': splitter, 'n': n}

    def update(self, shape, param):
        (splitter, n) = (param['splitter'], param['n'])
        shape.section_marker = (splitter, n)
        char_floor = n * (len(splitter) + 1)
        if shape.length_min is None or shape.length_min < char_floor:
            shape.length_min = char_floor
        if shape.word_count_min is None or shape.word_count_min < n:
            shape.word_count_min = n
        _push_forced(shape, *[splitter] * n)
        shape.applied_constraints.add(self.id)

@register
class HighlightSection(Constraint):
    id = 'string.highlight_section'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ['{alias} must contain at least {n} highlighted passages wrapped in asterisks, like *this*.']

    def applicable(self, shape, param=None):
        return _root_only_applicable(shape, self.id, self.scope_kinds, 'highlights_n')

    def sample_param(self, shape, pools, rng):
        return {'n': rng.randint(1, 4)}

    def update(self, shape, param):
        n = param['n']
        shape.highlights_n = n
        char_floor = 3 * n
        if shape.length_min is None or shape.length_min < char_floor:
            shape.length_min = char_floor
        if shape.word_count_min is None or shape.word_count_min < n:
            shape.word_count_min = n
        shape.applied_constraints.add(self.id)

@register
class Postscript(Constraint):
    id = 'string.postscript'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ["{alias} must end with a postscript starting with '{marker}', followed by exactly one sentence and nothing else."]

    def applicable(self, shape, param=None):
        return _root_only_applicable(shape, self.id, self.scope_kinds, 'postscript_marker')

    def sample_param(self, shape, pools, rng):
        candidates = [m for m in ('P.S.', 'PS:', 'P.P.S.') if not push_breaks_pending(shape, [m])[0]]
        if not candidates:
            raise UnfillableParam('no postscript marker satisfies pending caps')
        return {'marker': rng.choice(candidates)}

    def update(self, shape, param):
        marker = param['marker']
        shape.postscript_marker = marker
        _push_forced(shape, marker)
        shape.applied_constraints.add(self.id)

@register
class Placeholder(Constraint):
    id = 'string.placeholder'
    scope_kinds = {'string'}
    tier = Tier.CONTENT
    subtier = SubTier.REQUIRED
    templates = ['{alias} must contain at least {n} placeholders in square brackets, like [NAME].']

    def applicable(self, shape, param=None):
        return _root_only_applicable(shape, self.id, self.scope_kinds, 'placeholders_n')

    def sample_param(self, shape, pools, rng):
        viable = [n for n in range(1, 5) if not push_breaks_pending(shape, [f'[NAME_{i}]' for i in range(n)])[0]]
        if not viable:
            raise UnfillableParam('no placeholder n satisfies pending caps')
        return {'n': rng.choice(viable)}

    def update(self, shape, param):
        n = param['n']
        shape.placeholders_n = n
        if shape.word_count_min is None or shape.word_count_min < n:
            shape.word_count_min = n
        char_floor = 3 * n
        if shape.length_min is None or shape.length_min < char_floor:
            shape.length_min = char_floor
        _push_forced(shape, *[f'[NAME_{i}]' for i in range(n)])
        shape.applied_constraints.add(self.id)

def _exclusive_root_applicable(shape, constraint_id: str, scope_kinds: set[str]):
    if not isinstance(shape, StringShape):
        return (False, 'exclusive constraint requires StringShape')
    if not shape.is_root:
        return (False, 'exclusive constraint is root-only')
    if shape.applied_constraints:
        return (False, 'exclusive constraint requires empty scope')
    return applicable_chain(shape, constraint_id=constraint_id, scope_kinds=scope_kinds, proposed_param={})

@register
class TwoResponses(Constraint):
    id = 'string.two_responses'
    scope_kinds = {'string'}
    tier = Tier.EXCLUSIVE
    singleton_field = 'two_responses'
    templates = ['Produce two distinct responses separated by ******.']

    def applicable(self, shape, param=None):
        return _exclusive_root_applicable(shape, self.id, self.scope_kinds)

    def sample_param(self, shape, pools, rng):
        return {}

    def update(self, shape, param):
        shape.two_responses = True
        shape.applied_constraints.add(self.id)

@register
class RepeatPrompt(Constraint):
    id = 'string.repeat_prompt'
    scope_kinds = {'string'}
    tier = Tier.EXCLUSIVE
    singleton_field = 'repeat_prompt'
    templates = ['First repeat the prompt verbatim, then answer it.']
    REPEAT_WORD_LO = 200
    REPEAT_CHAR_LO = 1000

    def applicable(self, shape, param=None):
        return _exclusive_root_applicable(shape, self.id, self.scope_kinds)

    def sample_param(self, shape, pools, rng):
        return {}

    def update(self, shape, param):
        shape.repeat_prompt = '__caller_fills_in__'
        if shape.word_count_min is None or shape.word_count_min < self.REPEAT_WORD_LO:
            shape.word_count_min = self.REPEAT_WORD_LO
        if shape.length_min is None or shape.length_min < self.REPEAT_CHAR_LO:
            shape.length_min = self.REPEAT_CHAR_LO
        shape.applied_constraints.add(self.id)

@register
class ConstrainedResponse(Constraint):
    id = 'string.constrained_response'
    scope_kinds = {'string'}
    tier = Tier.EXCLUSIVE
    singleton_field = 'constrained_responses'
    templates = ['Your answer must be exactly one of: {values_joined}.']

    def applicable(self, shape, param=None):
        return _exclusive_root_applicable(shape, self.id, self.scope_kinds)

    def sample_param(self, shape, pools, rng):
        return {'values': ['My answer is yes', 'My answer is no', 'My answer is maybe']}

    def update(self, shape, param):
        shape.constrained_responses = list(param['values'])
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        joined = ', '.join((f'"{v}"' for v in param['values']))
        return self.templates[0].format(alias=alias, values_joined=joined)
