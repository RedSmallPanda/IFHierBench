from __future__ import annotations
import json
from typing import Any
from .core import ConstraintNode, ConstraintResult, NodeResult

def node_to_dict(node: ConstraintNode) -> dict[str, Any]:
    d: dict[str, Any] = {'id': node.id, 'description': node.description}
    if node.source:
        d['source'] = node.source
    if node.extractor:
        d['extractor'] = node.extractor
        if node.extractor_params:
            d['extractor_params'] = node.extractor_params
    if node.checker:
        d['checker'] = node.checker
        if node.checker_params:
            d['checker_params'] = node.checker_params
    if node.quantifier:
        d['quantifier'] = node.quantifier
    if node.children:
        d['children'] = [node_to_dict(c) for c in node.children]
    return d

def dict_to_node(d: dict[str, Any]) -> ConstraintNode:
    return ConstraintNode(id=d['id'], description=d.get('description', ''), source=d.get('source'), extractor=d.get('extractor'), extractor_params=d.get('extractor_params', {}), checker=d.get('checker'), checker_params=d.get('checker_params', {}), quantifier=d.get('quantifier'), children=[dict_to_node(c) for c in d.get('children', [])])

def tree_to_json(node: ConstraintNode, indent: int=2) -> str:
    return json.dumps(node_to_dict(node), indent=indent, ensure_ascii=False)

def tree_from_json(json_str: str) -> ConstraintNode:
    return dict_to_node(json.loads(json_str))

def result_to_dict(result: NodeResult) -> dict[str, Any]:
    d: dict[str, Any] = {'node_id': result.node_id, 'description': result.description, 'status': result.status.value}
    if result.extracted is not None:
        d['extracted'] = result.extracted
    if result.error:
        d['error'] = result.error
    if result.children:
        d['children'] = [result_to_dict(c) for c in result.children]
    return d

def dict_to_result(d: dict[str, Any]) -> NodeResult:
    return NodeResult(node_id=d['node_id'], description=d.get('description', ''), status=ConstraintResult(d['status']), extracted=d.get('extracted'), error=d.get('error'), children=[dict_to_result(c) for c in d.get('children', [])])

def result_to_json(result: NodeResult, indent: int=2) -> str:
    return json.dumps(result_to_dict(result), indent=indent, ensure_ascii=False)

def result_from_json(json_str: str) -> NodeResult:
    return dict_to_result(json.loads(json_str))
