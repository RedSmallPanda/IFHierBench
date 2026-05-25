from __future__ import annotations
from . import Constraint, UnfillableParam, register
from ..shape import ArrayShape, new_shape
from ..feasibility import applicable_chain, array_unique_pin_conflict

@register
class JsonHasKeys(Constraint):
    id = 'json.has_keys'
    scope_kinds = {'object'}
    templates = ['{alias} must include at least the following keys: {keys_joined}.', 'Include at least these keys in {alias}: {keys_joined}.', '{alias} must contain at least the keys {keys_joined}.']

    def applicable(self, shape, param=None):
        p = param or {}
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'required_keys': p.get('keys', [])})

    def sample_param(self, shape, pools, rng):
        already = set(shape.required_keys) | set(shape.forbidden_keys) | pools.used_identifiers
        cap = shape.n_keys_max if shape.n_keys_max is not None else 6
        room = max(1, cap - len(shape.required_keys))
        target_n = rng.randint(1, min(3, room))
        pool = [w for w in pools.identifiers if w not in already]
        if len(pool) < target_n:
            raise UnfillableParam('identifier pool too small for has_keys')
        picked = rng.sample(pool, target_n)
        return {'keys': picked}

    def update(self, shape, param):
        shape.required_keys.extend(param['keys'])
        for k in param['keys']:
            shape.value_shapes.setdefault(k, new_shape('any'))
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        pools.used_identifiers.update(param['keys'])

    def render_nl(self, param, alias, rng):
        quoted = [f'"{k}"' for k in param['keys']]
        joined = ', '.join(quoted[:-1]) + f', and {quoted[-1]}' if len(quoted) > 1 else quoted[0]
        return rng.choice(self.templates).format(alias=alias, keys_joined=joined)

@register
class JsonKeyCount(Constraint):
    id = 'json.key_count'
    scope_kinds = {'object'}
    templates = ['{alias} must have {rel} {n} top-level keys.', 'Use {rel} {n} keys at the root of {alias}.', '{alias} should contain {rel} {n} keys.']

    def applicable(self, shape, param=None):
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'n_keys_min': (param or {}).get('n_keys_min'), 'n_keys_max': (param or {}).get('n_keys_max')})

    def sample_param(self, shape, pools, rng):
        existing_lo = len(shape.required_keys)
        rel = rng.choice(['eq', 'at_least', 'at_most'])
        n = rng.randint(max(1, existing_lo), 6)
        if rel == 'eq':
            return {'rel': rel, 'n': n, 'n_keys_min': n, 'n_keys_max': n}
        if rel == 'at_least':
            return {'rel': rel, 'n': n, 'n_keys_min': n, 'n_keys_max': None}
        return {'rel': rel, 'n': n, 'n_keys_min': None, 'n_keys_max': n}

    def update(self, shape, param):
        if param['n_keys_min'] is not None:
            shape.n_keys_min = param['n_keys_min']
        if param['n_keys_max'] is not None:
            shape.n_keys_max = param['n_keys_max']
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        return rng.choice(self.templates).format(alias=alias, rel=rel_map[param['rel']], n=param['n'])

@register
class ArrayLength(Constraint):
    id = 'array.length'
    scope_kinds = {'array'}
    templates = ['{alias} must have {rel} {n} elements.', '{alias} must contain {rel} {n} items.', 'Include {rel} {n} entries in {alias}.']

    def applicable(self, shape, param=None):
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'length_min': (param or {}).get('length_min'), 'length_max': (param or {}).get('length_max')})

    def sample_param(self, shape, pools, rng):
        rel = rng.choice(['eq', 'at_least', 'at_most'])
        n = rng.randint(2, 10)
        if rel == 'eq':
            return {'rel': rel, 'n': n, 'length_min': n, 'length_max': n}
        if rel == 'at_least':
            return {'rel': rel, 'n': n, 'length_min': n, 'length_max': None}
        return {'rel': rel, 'n': n, 'length_min': None, 'length_max': n}

    def update(self, shape, param):
        if param['length_min'] is not None:
            shape.length_min = param['length_min']
        if param['length_max'] is not None:
            shape.length_max = param['length_max']
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        return rng.choice(self.templates).format(alias=alias, rel=rel_map[param['rel']], n=param['n'])

@register
class ListItemsUnique(Constraint):
    id = 'list.items_unique'
    scope_kinds = {'array'}
    templates = ['All items in {alias} must be unique.', 'No item in {alias} may repeat.']

    def applicable(self, shape, param=None):
        if isinstance(shape, ArrayShape) and shape.element_shapes:
            indices = list(shape.element_shapes.keys())
            for (i, idx_i) in enumerate(indices):
                sib_i = shape.element_shapes[idx_i]
                pin_i = None
                vs_i = getattr(sib_i, 'value_set', None)
                if vs_i is not None:
                    pin_i = ('value_in_set', tuple(vs_i))
                if pin_i is None:
                    continue
                (ok, reason) = array_unique_pin_conflict(shape, idx_i, pin_i)
                if not ok:
                    return (False, reason)
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={})

    def sample_param(self, shape, pools, rng):
        return {}

    def update(self, shape, param):
        shape.items_unique = True
        shape.applied_constraints.add(self.id)

@register
class ArrayElementsAt(Constraint):
    id = 'array.elements_at'
    scope_kinds = {'array'}
    templates = ['Items at positions {positions_joined} of {alias} must satisfy the constraints below.', 'The following positions in {alias} have specific requirements: {positions_joined}.', '{alias}: items {positions_joined} must satisfy the requirements detailed below.']

    def applicable(self, shape, param=None):
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={})

    def sample_param(self, shape, pools, rng):
        cap = shape.length_min or shape.length_max or 5
        cap = max(1, cap)
        already = set(shape.element_shapes.keys())
        available = [i for i in range(cap) if i not in already]
        if not available:
            raise UnfillableParam('no array positions available')
        target_n = rng.randint(1, min(3, len(available)))
        indices = sorted(rng.sample(available, target_n))
        return {'indices': indices}

    def update(self, shape, param):
        for idx in param['indices']:
            shape.element_shapes.setdefault(idx, new_shape('any'))
        max_idx = max(param['indices'])
        if shape.length_min is None or shape.length_min < max_idx + 1:
            shape.length_min = max_idx + 1
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        positions = [str(i + 1) for i in param['indices']]
        if len(positions) == 1:
            joined = positions[0]
        elif len(positions) == 2:
            joined = f'{positions[0]} and {positions[1]}'
        else:
            joined = ', '.join(positions[:-1]) + f', and {positions[-1]}'
        return rng.choice(self.templates).format(alias=alias, positions_joined=joined)

@register
class MarkdownHeadingCount(Constraint):
    id = 'markdown.heading_count'
    scope_kinds = {'markdown'}
    templates = ['{alias} must include {rel} {n} headings{level_suffix}.', 'Use {rel} {n}{level_suffix} headings in {alias}.', '{alias} should contain {rel} {n} headings{level_suffix}.']

    def applicable(self, shape, param=None):
        return (False, 'heading_count is deferred to sampler post-loop')

    def sample_param(self, shape, pools, rng):
        rel = rng.choice(['eq', 'at_least', 'at_most'])
        n = rng.randint(1, 5)
        level = rng.choice([None, 1, 2, 3])
        lo = hi = None
        if rel == 'eq':
            lo = hi = n
        elif rel == 'at_least':
            lo = n
        else:
            hi = n
        return {'rel': rel, 'n': n, 'level': level, 'lo': lo, 'hi': hi}

    def update(self, shape, param):
        level = param['level']
        existing = shape.heading_counts.get(level, (None, None))
        new_lo = param['lo'] if param['lo'] is not None else existing[0]
        new_hi = param['hi'] if param['hi'] is not None else existing[1]
        shape.heading_counts[level] = (new_lo, new_hi)
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        level_suffix = f" at level H{param['level']}" if param['level'] else ''
        return rng.choice(self.templates).format(alias=alias, rel=rel_map[param['rel']], n=param['n'], level_suffix=level_suffix)

@register
class MarkdownHasHeading(Constraint):
    id = 'markdown.has_heading'
    scope_kinds = {'markdown'}
    templates_root = ['The response must include the following headings: {headings_joined}.', 'Include these top-level headings: {headings_joined}.', 'The response should contain headings: {headings_joined}.']
    templates_nested = ['{alias} must include sub-headings: {headings_joined}.', 'Within {alias}, include the following sub-headings: {headings_joined}.', '{alias} should contain the sub-headings {headings_joined}.']
    templates_nested_generic = ['{alias} must include the following headings: {headings_joined}.', 'Within {alias}, include the headings: {headings_joined}.', '{alias} should contain the headings {headings_joined}.']
    templates = templates_root

    def applicable(self, shape, param=None):
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={})

    def _pick_unique_title(self, pools, rng, taken: set[str]) -> str:
        avail = [t for t in pools.titles if t not in taken]
        if avail:
            return rng.choice(avail)
        bases = pools.titles or list(pools.used_titles) or ['Section']
        for _ in range(64):
            base = rng.choice(bases)
            n = pools.title_reuse_counts.get(base, 0) + 1
            cand = f'{base}_{n}'
            pools.title_reuse_counts[base] = n
            if cand not in taken:
                return cand
        raise UnfillableParam('no heading title available (reuse fallback exhausted)')

    def sample_param(self, shape, pools, rng):
        if shape.heading_level is None:
            if shape.parent_heading_level == 0:
                level = 1
            else:
                level = shape.parent_heading_level + 1
            if level > 6:
                raise UnfillableParam(f'heading depth would exceed H6 (parent_level={shape.parent_heading_level})')
        else:
            level = shape.heading_level
        existing_texts = {t for (t, _) in shape.required_headings} | pools.used_titles
        target_n = rng.randint(1, 3)
        picked: list[str] = []
        taken = set(existing_texts)
        for _ in range(target_n):
            t = self._pick_unique_title(pools, rng, taken)
            picked.append(t)
            taken.add(t)
        headings = [(t, level) for t in picked]
        return {'headings': headings, 'level': level}

    def update(self, shape, param):
        if shape.heading_level is None:
            shape.heading_level = param['level']
        for (text, level) in param['headings']:
            shape.required_headings.append((text, level))
            shape.section_shapes.setdefault(text, new_shape('any'))
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        for (text, _) in param['headings']:
            pools.used_titles.add(text)

    def render_nl(self, param, alias, rng):
        parts = [f'"{text}"' for (text, _) in param['headings']]
        if len(parts) == 1:
            joined = parts[0]
        elif len(parts) == 2:
            joined = f'{parts[0]} and {parts[1]}'
        else:
            joined = ', '.join(parts[:-1]) + f', and {parts[-1]}'
        a = alias.lower()
        if alias == 'the response' or alias.startswith('the response (#'):
            templates = self.templates_root
        elif a.startswith('the section under heading'):
            templates = self.templates_nested
        else:
            templates = self.templates_nested_generic
        return rng.choice(templates).format(alias=alias, headings_joined=joined)

@register
class MarkdownHasCodeBlock(Constraint):
    id = 'markdown.has_code_block'
    scope_kinds = {'markdown'}
    templates = ['{alias} must contain at least one {language} code block. The code inside must not contain any comments.', 'Include a fenced {language} block in {alias}. Do not include comments inside the code.', '{alias} should have {rel} {n} {language} code block(s). Do not write any comments in the code.']
    _LANGS = ['python', 'javascript', 'json', 'bash', 'sql']

    def applicable(self, shape, param=None):
        return (False, 'has_code_block is deferred to sampler post-loop')

    def sample_param(self, shape, pools, rng):
        rel = rng.choice(['eq', 'at_least', 'at_most'])
        n = rng.randint(1, 3)
        lang = rng.choice(self._LANGS)
        lo = hi = None
        if rel == 'eq':
            lo = hi = n
        elif rel == 'at_least':
            lo = n
        else:
            hi = n
        return {'rel': rel, 'n': n, 'language': lang, 'code_block_count_min': lo, 'code_block_count_max': hi}

    def update(self, shape, param):
        if param['code_block_count_min'] is not None:
            shape.code_block_count_min = param['code_block_count_min']
        if param['code_block_count_max'] is not None:
            shape.code_block_count_max = param['code_block_count_max']
        if param['language'] not in shape.code_block_languages:
            shape.code_block_languages.append(param['language'])
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        if param['rel'] == 'at_least' and param['n'] == 1:
            idx = rng.choice([0, 1])
            return self.templates[idx].format(alias=alias, language=param['language'])
        return self.templates[2].format(alias=alias, rel=rel_map[param['rel']], n=param['n'], language=param['language'])

@register
class LabeledHasLabels(Constraint):
    id = 'labeled.has_labels'
    scope_kinds = {'labeled'}
    templates = ['{alias} must include at least the labels: {labels_joined}, with each label placed at the start of a line followed by a colon, such as "Topic:" or "**Background**:".', 'Include at least these labeled sections in {alias}: {labels_joined}. Each label appears at the start of a line followed by a colon, such as "Topic:" or "**Background**:".', '{alias} must contain at least sections labeled {labels_joined}, with each label at the start of a line followed by a colon, such as "Topic:" or "**Background**:".']

    def applicable(self, shape, param=None):
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'required_labels': (param or {}).get('labels', [])})

    def sample_param(self, shape, pools, rng):
        already = set(shape.required_labels) | pools.used_identifiers
        cap = shape.section_count_max if shape.section_count_max is not None else 5
        room = max(1, cap - len(shape.required_labels))
        target_n = rng.randint(1, min(3, room))
        pool = [w for w in pools.identifiers if w not in already]
        if len(pool) < target_n:
            raise UnfillableParam('no labels available')
        picked = rng.sample(pool, target_n)
        return {'labels': picked}

    def update(self, shape, param):
        shape.required_labels.extend(param['labels'])
        for L in param['labels']:
            shape.body_shapes.setdefault(L, new_shape('any'))
        shape.applied_constraints.add(self.id)

    def commit_to_pools(self, pools, param):
        pools.used_identifiers.update(param['labels'])

    def render_nl(self, param, alias, rng):
        quoted = [f'"{L}"' for L in param['labels']]
        joined = ', '.join(quoted[:-1]) + f', and {quoted[-1]}' if len(quoted) > 1 else quoted[0]
        return rng.choice(self.templates).format(alias=alias, labels_joined=joined)

@register
class LabeledSectionCount(Constraint):
    id = 'labeled.section_count'
    scope_kinds = {'labeled'}
    templates = ['{alias} must contain {rel} {n} labeled sections. Mark each section with a label followed by a colon at the start of a line, such as "Topic:" or "**Background**:".', 'Use {rel} {n} labels in {alias}. Each label appears at the start of a line followed by a colon, such as "Topic:" or "**Background**:".']

    def applicable(self, shape, param=None):
        return applicable_chain(shape, constraint_id=self.id, scope_kinds=self.scope_kinds, proposed_param={'section_count_min': (param or {}).get('section_count_min'), 'section_count_max': (param or {}).get('section_count_max')})

    def sample_param(self, shape, pools, rng):
        existing_lo = len(shape.required_labels)
        rel = rng.choice(['eq', 'at_least', 'at_most'])
        n = rng.randint(max(2, existing_lo), 5)
        lo = hi = None
        if rel == 'eq':
            lo = hi = n
        elif rel == 'at_least':
            lo = n
        else:
            hi = n
        return {'rel': rel, 'n': n, 'section_count_min': lo, 'section_count_max': hi}

    def update(self, shape, param):
        if param['section_count_min'] is not None:
            shape.section_count_min = param['section_count_min']
        if param['section_count_max'] is not None:
            shape.section_count_max = param['section_count_max']
        shape.applied_constraints.add(self.id)

    def render_nl(self, param, alias, rng):
        rel_map = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}
        return rng.choice(self.templates).format(alias=alias, rel=rel_map[param['rel']], n=param['n'])
