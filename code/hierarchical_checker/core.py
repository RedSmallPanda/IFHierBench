from __future__ import annotations
import enum
from dataclasses import dataclass, field
from typing import Any, Literal

class ConstraintResult(enum.Enum):
    PASS = 'PASS'
    FAIL = 'FAIL'
    NOT_APPLICABLE = 'NOT_APPLICABLE'

@dataclass
class ConstraintNode:
    id: str
    description: str
    source: str | None = None
    extractor: str | None = None
    extractor_params: dict[str, Any] = field(default_factory=dict)
    checker: str | None = None
    checker_params: dict[str, Any] = field(default_factory=dict)
    quantifier: Literal['all', 'any', 'none'] | None = None
    children: list[ConstraintNode] = field(default_factory=list)

@dataclass
class NodeResult:
    node_id: str
    description: str
    status: ConstraintResult
    extracted: list[str] | None = None
    error: str | None = None
    children: list[NodeResult] = field(default_factory=list)

class TreeEvaluator:

    def __init__(self, extractor_registry: dict, checker_registry: dict):
        self._extractors = extractor_registry
        self._checkers = checker_registry

    def evaluate(self, root: ConstraintNode, response: str) -> NodeResult:
        return self._eval_node(root, response)

    def _eval_node(self, node: ConstraintNode, scope: str) -> NodeResult:
        scopes = [scope]
        if node.extractor:
            ext = self._extractors.get(node.extractor)
            if ext is None:
                return NodeResult(node_id=node.id, description=node.description, status=ConstraintResult.FAIL, error=f'Unknown extractor: {node.extractor}', children=self._mark_children_na(node.children))
            result = ext.extract(scope, **node.extractor_params)
            if not result.success:
                return NodeResult(node_id=node.id, description=node.description, status=ConstraintResult.FAIL, error=result.error, children=self._mark_children_na(node.children))
            scopes = result.values
        if node.checker:
            chk = self._checkers.get(node.checker)
            if chk is None:
                return NodeResult(node_id=node.id, description=node.description, status=ConstraintResult.FAIL, error=f'Unknown checker: {node.checker}', children=self._mark_children_na(node.children))
            passed = self._run_checker(chk, scopes, node.quantifier, node.checker_params)
            if not passed:
                return NodeResult(node_id=node.id, description=node.description, status=ConstraintResult.FAIL, extracted=scopes, children=self._mark_children_na(node.children))
        child_results = []
        if node.quantifier in ('all', 'any', 'none') and len(scopes) > 1:
            per_scope_results: list[list[NodeResult]] = []
            for s in scopes:
                per_scope_results.append(self._eval_children_with_quotation_gate(node.children, s))
            for (ci, child) in enumerate(node.children):
                per_item = [scope_res[ci] for scope_res in per_scope_results]
                child_results.append(self._aggregate_per_item(child, per_item))
        else:
            effective_scope = scopes[0] if scopes else scope
            child_results = self._eval_children_with_quotation_gate(node.children, effective_scope)
        return NodeResult(node_id=node.id, description=node.description, status=ConstraintResult.PASS, extracted=scopes, children=child_results)

    def _eval_children_with_quotation_gate(self, children: list[ConstraintNode], scope: str) -> list[NodeResult]:
        quote_idx = next((i for (i, c) in enumerate(children) if c.checker == 'ifeval.quotation'), None)
        if quote_idx is None:
            return [self._eval_node(c, scope) for c in children]
        quote_result = self._eval_node(children[quote_idx], scope)
        results: list[NodeResult | None] = [None] * len(children)
        results[quote_idx] = quote_result
        if quote_result.status == ConstraintResult.FAIL:
            for (i, c) in enumerate(children):
                if i == quote_idx:
                    continue
                results[i] = NodeResult(node_id=c.id, description=c.description, status=ConstraintResult.NOT_APPLICABLE, children=self._mark_children_na(c.children))
            return results
        s = scope.strip()
        if len(s) >= 2 and s.startswith('"') and s.endswith('"'):
            inner = s[1:-1]
        elif len(s) >= 2 and s.startswith('“') and s.endswith('”'):
            inner = s[1:-1]
        else:
            inner = scope
        for (i, c) in enumerate(children):
            if i == quote_idx:
                continue
            results[i] = self._eval_node(c, inner)
        return results

    def _run_checker(self, checker, scopes: list[str], quantifier: str | None, params: dict) -> bool:
        if quantifier == 'all':
            return all((checker.check(s, **params) for s in scopes))
        elif quantifier == 'any':
            return any((checker.check(s, **params) for s in scopes))
        elif quantifier == 'none':
            return not any((checker.check(s, **params) for s in scopes))
        else:
            return checker.check(scopes[0], **params)

    def _aggregate_per_item(self, child: ConstraintNode, per_item: list[NodeResult]) -> NodeResult:
        all_pass = all((r.status == ConstraintResult.PASS for r in per_item))
        return NodeResult(node_id=child.id, description=child.description, status=ConstraintResult.PASS if all_pass else ConstraintResult.FAIL, children=[c for r in per_item for c in r.children])

    def _mark_children_na(self, children: list[ConstraintNode]) -> list[NodeResult]:
        results = []
        for child in children:
            results.append(NodeResult(node_id=child.id, description=child.description, status=ConstraintResult.NOT_APPLICABLE, children=self._mark_children_na(child.children)))
        return results
