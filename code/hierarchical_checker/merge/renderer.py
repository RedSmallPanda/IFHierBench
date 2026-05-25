from __future__ import annotations
import hashlib
import random
from dataclasses import dataclass
from .registry import MERGE_TEMPLATES_2TUPLE, MERGE_TEMPLATES_3TUPLE, build_slots
from .site_finder import CFBEntityTarget, find_cfb_sites, find_merge_sites
MERGE_P = 0.8

@dataclass
class MergeDecision:
    scope_node_id: str
    available_checkers: tuple[str, ...]
    bernoulli_hit: bool
    chosen_template_key: tuple[str, ...] | None
    merged_sentence: str | None

@dataclass
class CFBDecision:
    parent_node_id: str
    parent_checker: str
    bernoulli_hit: bool
    merged: bool
    n_entities: int
    n_entities_merged: int

def _site_rng(row_id: str, scope_node_id: str, seed: int) -> random.Random:
    h = hashlib.sha256(f'{seed}|{row_id}|{scope_node_id}'.encode()).digest()
    return random.Random(int.from_bytes(h[:8], 'big'))

def _cfb_rng(row_id: str, parent_node_id: str, seed: int) -> random.Random:
    h = hashlib.sha256(f'{seed}|cfb|{row_id}|{parent_node_id}'.encode()).digest()
    return random.Random(int.from_bytes(h[:8], 'big'))

def _best_template_key(available: set[str]) -> tuple[str, ...] | None:
    for key in MERGE_TEMPLATES_3TUPLE:
        if set(key).issubset(available):
            return key
    for key in MERGE_TEMPLATES_2TUPLE:
        if set(key).issubset(available):
            return key
    return None

def _render_merged_sentence(template_key: tuple[str, ...], scope_alias: str, children_at_site: list[dict]) -> str:
    participating = {c.get('checker'): c.get('checker_params') or {} for c in children_at_site if c.get('checker') in template_key}
    slots = build_slots(scope_alias, participating)
    if len(template_key) == 3:
        tpl = MERGE_TEMPLATES_3TUPLE[template_key]
    else:
        tpl = MERGE_TEMPLATES_2TUPLE[template_key]
    return tpl.format(**slots)

def _lowercase_first(s: str) -> str:
    if not s:
        return s
    return s[0].lower() + s[1:]

def _capitalize_first(s: str) -> str:
    if not s:
        return s
    return s[0].upper() + s[1:]

def _strip_trailing_period(s: str) -> str:
    return s[:-1] if s.endswith('.') else s

def _render_cfb_entity_clause(target: CFBEntityTarget) -> tuple[str, set[int]]:
    leaves = target.sub_scope_node.get('children') or []
    mergeable = [leaves[i] for i in target.mergeable_child_indices]
    if not mergeable:
        return ('', set())
    available = {c.get('checker') for c in mergeable if c.get('checker')}
    template_key: tuple[str, ...] | None = None
    for key in MERGE_TEMPLATES_3TUPLE:
        if set(key).issubset(available):
            template_key = key
            break
    if template_key is None:
        for key in MERGE_TEMPLATES_2TUPLE:
            if set(key).issubset(available):
                template_key = key
                break
    if template_key is not None:
        sentence = _render_merged_sentence(template_key, target.scope_alias, mergeable)
        consumed_abs: set[int] = set()
        for (rel_idx, leaf) in enumerate(mergeable):
            if leaf.get('checker') in template_key:
                consumed_abs.add(target.mergeable_child_indices[rel_idx])
        return (_strip_trailing_period(_lowercase_first(sentence)), consumed_abs)
    abs_idx = target.mergeable_child_indices[0]
    leaf = leaves[abs_idx]
    leaf_desc = leaf.get('description') or ''
    return (_strip_trailing_period(_lowercase_first(leaf_desc)), {abs_idx})

def _render_cfb_merged(parent_desc: str, entity_clauses: list[str]) -> str:
    head = _strip_trailing_period(parent_desc)
    joined = head
    for clause in entity_clauses:
        joined += ', and ' + clause
    return joined + '.'

def rewrite_prompt(row: dict, seed: int=2026) -> tuple[str, list[MergeDecision], list[CFBDecision]]:
    tree = row['constraint_tree']
    row_id = row['id']
    cfb_sites = find_cfb_sites(tree)
    cfb_outcomes: dict[str, str] = {}
    cfb_consumed: set[tuple[str, int]] = set()
    cfb_owned_subscope_ids: set[str] = set()
    cfb_decisions: list[CFBDecision] = []
    for cfb in cfb_sites:
        parent_id = cfb.parent_node.get('id', '?')
        parent_checker = cfb.parent_node.get('checker', '?')
        rng = _cfb_rng(row_id, parent_id, seed)
        hit = rng.random() < MERGE_P
        n_entities = len(cfb.entity_targets)
        n_entities_merged = 0
        if hit:
            clauses: list[str] = []
            for target in cfb.entity_targets:
                (clause, consumed_abs) = _render_cfb_entity_clause(target)
                if not clause:
                    continue
                clauses.append(clause)
                n_entities_merged += 1
                sub_scope_id = target.sub_scope_node.get('id', '?')
                cfb_owned_subscope_ids.add(sub_scope_id)
                for abs_idx in consumed_abs:
                    cfb_consumed.add((sub_scope_id, abs_idx))
            if clauses:
                parent_desc = cfb.parent_node.get('description') or ''
                merged_sentence = _render_cfb_merged(parent_desc, clauses)
                cfb_outcomes[parent_id] = merged_sentence
        cfb_decisions.append(CFBDecision(parent_node_id=parent_id, parent_checker=parent_checker, bernoulli_hit=hit, merged=parent_id in cfb_outcomes, n_entities=n_entities, n_entities_merged=n_entities_merged))
    sites = find_merge_sites(tree)
    decisions: list[MergeDecision] = []
    merge_outcomes: dict[str, tuple[tuple[str, ...], str]] = {}
    for site in sites:
        scope_id = site.scope_node.get('id', '?')
        children = [site.scope_node['children'][i] for i in site.child_indices]
        available = {c.get('checker') for c in children if c.get('checker')}
        rng = _site_rng(row_id, scope_id, seed)
        hit = rng.random() < MERGE_P
        chosen_key: tuple[str, ...] | None = None
        merged_sentence: str | None = None
        if hit and scope_id not in cfb_owned_subscope_ids:
            chosen_key = _best_template_key(available)
            if chosen_key is not None:
                merged_sentence = _render_merged_sentence(chosen_key, site.scope_alias, children)
                merge_outcomes[scope_id] = (chosen_key, merged_sentence)
        decisions.append(MergeDecision(scope_node_id=scope_id, available_checkers=tuple(sorted(available)), bernoulli_hit=hit, chosen_template_key=chosen_key, merged_sentence=merged_sentence))
    body_lines: list[str] = []

    def walk(node: dict, is_root: bool) -> None:
        children = node.get('children') or []
        scope_id = node.get('id')
        outcome = merge_outcomes.get(scope_id)
        if outcome is not None:
            (chosen_key, merged_sentence) = outcome
            merged_checkers = set(chosen_key)
        else:
            merged_checkers = set()
        first_merged_emitted = False
        for (idx, c) in enumerate(children):
            ck = c.get('checker')
            cid = c.get('id')
            if outcome is not None and ck in merged_checkers and (not c.get('children')):
                if not first_merged_emitted:
                    body_lines.append(outcome[1])
                    first_merged_emitted = True
                continue
            if (scope_id, idx) in cfb_consumed:
                walk(c, False)
                continue
            cfb_replacement = cfb_outcomes.get(cid)
            if cfb_replacement is not None:
                body_lines.append(cfb_replacement)
                walk(c, False)
                continue
            d = c.get('description') or ''
            if d and (not d.startswith('Sub-scope:')):
                body_lines.append(d)
            walk(c, False)
    walk(tree, True)
    task_text = (row.get('task') or '').strip()
    root_desc = tree.get('description') or ''
    if root_desc and (not root_desc.endswith('root')):
        body_lines = [root_desc] + body_lines
    context_obj = row.get('context') or {}
    context_text = ''
    if context_obj.get('present'):
        context_text = (context_obj.get('text') or '').strip()
    if not context_text:
        full = row.get('full_prompt', '')
        if '\n------\n' in full:
            context_text = full.split('\n------\n', 1)[1].strip()
    out = f'{_capitalize_first(task_text)}\n' + '\n'.join((_capitalize_first(b) for b in body_lines))
    if context_text:
        out += f'\n------\n{context_text}'
    return (out, decisions, cfb_decisions)
