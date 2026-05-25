from __future__ import annotations
import re
from dataclasses import dataclass
from .registry import CF_B_PARENT_CHECKERS, MERGEABLE_CHECKERS
_SUB_SCOPE_RE = re.compile('^Sub-scope:\\s*(.+?)\\s*\\(kind=')
_ROOT_FMT_ALIAS: dict[str, str] = {'json': 'the response', 'list': 'the list', 'markdown': 'the response', 'labeled': 'the response', 'string': 'the response'}

@dataclass
class MergeSite:
    scope_node: dict
    scope_alias: str
    child_indices: list[int]

def _scope_alias(node: dict) -> str | None:
    desc = node.get('description') or ''
    m = _SUB_SCOPE_RE.match(desc)
    if m:
        return m.group(1).strip()
    nid = node.get('id') or ''
    if '@d0' in nid and '->' not in nid:
        fmt = nid.split('@', 1)[0]
        if fmt in _ROOT_FMT_ALIAS:
            return _ROOT_FMT_ALIAS[fmt]
    return None

def _is_mergeable_leaf(child: dict) -> bool:
    if child.get('children'):
        return False
    ck = child.get('checker') or ''
    return ck in MERGEABLE_CHECKERS

def find_merge_sites(tree: dict) -> list[MergeSite]:
    sites: list[MergeSite] = []

    def walk(node: dict) -> None:
        alias = _scope_alias(node)
        if alias is not None:
            children = node.get('children') or []
            indices = [i for (i, c) in enumerate(children) if _is_mergeable_leaf(c)]
            if len(indices) >= 2:
                sites.append(MergeSite(scope_node=node, scope_alias=alias, child_indices=indices))
        for c in node.get('children') or []:
            walk(c)
    walk(tree)
    return sites

@dataclass
class CFBEntityTarget:
    scope_alias: str
    sub_scope_node: dict
    mergeable_child_indices: list[int]

@dataclass
class CFBSite:
    parent_node: dict
    entity_targets: list[CFBEntityTarget]

def _sub_scope_kind(desc: str) -> str | None:
    m = re.search('\\(kind=([^)]+)\\)', desc or '')
    return m.group(1).strip() if m else None

def _sub_scope_alias(desc: str) -> str | None:
    m = _SUB_SCOPE_RE.match(desc or '')
    return m.group(1).strip() if m else None

def _collect_entity_targets(node: dict) -> list[CFBEntityTarget]:
    targets: list[CFBEntityTarget] = []
    for c in node.get('children') or []:
        desc = c.get('description') or ''
        if not desc.startswith('Sub-scope:'):
            continue
        if _sub_scope_kind(desc) != 'string':
            continue
        alias = _sub_scope_alias(desc)
        if not alias:
            continue
        leaves = c.get('children') or []
        mergeable_idxs = [i for (i, leaf) in enumerate(leaves) if _is_mergeable_leaf(leaf)]
        if not mergeable_idxs:
            continue
        targets.append(CFBEntityTarget(scope_alias=alias, sub_scope_node=c, mergeable_child_indices=mergeable_idxs))
    return targets

def find_cfb_sites(tree: dict) -> list[CFBSite]:
    sites: list[CFBSite] = []

    def walk(node: dict) -> None:
        ck = node.get('checker')
        if ck in CF_B_PARENT_CHECKERS:
            targets = _collect_entity_targets(node)
            if targets:
                sites.append(CFBSite(parent_node=node, entity_targets=targets))
        for c in node.get('children') or []:
            walk(c)
    walk(tree)
    return sites
