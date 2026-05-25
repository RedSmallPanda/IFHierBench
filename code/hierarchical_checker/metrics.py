from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any
from .core import ConstraintResult, NodeResult

def _collect_nodes(result: NodeResult, depth: int=0) -> list[tuple[NodeResult, int]]:
    nodes = [(result, depth)]
    for child in result.children:
        nodes.extend(_collect_nodes(child, depth + 1))
    return nodes

def _max_depth(result: NodeResult, depth: int=0) -> int:
    if not result.children:
        return depth
    return max((_max_depth(c, depth + 1) for c in result.children))

def prompt_strict_pass(result: NodeResult) -> bool:
    nodes = _collect_nodes(result)
    for (node, _) in nodes:
        if node.status == ConstraintResult.FAIL:
            return False
    return True

@dataclass
class BenchmarkMetrics:
    total_prompts: int = 0
    strict_pass_count: int = 0
    strict_accuracy: float = 0.0
    level_stats: dict[int, tuple[int, int]] = field(default_factory=dict)
    level_accuracy: dict[int, float] = field(default_factory=dict)
    depth_weighted_score: float = 0.0
    format_stats: dict[str, tuple[int, int]] = field(default_factory=dict)
    format_accuracy: dict[str, float] = field(default_factory=dict)
    total_nodes: int = 0
    total_pass: int = 0
    total_fail: int = 0
    total_na: int = 0
    node_accuracy: float = 0.0

def compute_metrics(results: list[NodeResult], format_labels: list[str] | None=None) -> BenchmarkMetrics:
    m = BenchmarkMetrics(total_prompts=len(results))
    level_pass: dict[int, int] = defaultdict(int)
    level_total: dict[int, int] = defaultdict(int)
    weighted_sum = 0.0
    weight_total = 0.0
    format_pass: dict[str, int] = defaultdict(int)
    format_total: dict[str, int] = defaultdict(int)
    for (i, result) in enumerate(results):
        is_strict = prompt_strict_pass(result)
        if is_strict:
            m.strict_pass_count += 1
        if format_labels and i < len(format_labels):
            fmt = format_labels[i]
            format_total[fmt] += 1
            if is_strict:
                format_pass[fmt] += 1
        nodes = _collect_nodes(result)
        for (node, depth) in nodes:
            if node.status == ConstraintResult.NOT_APPLICABLE:
                m.total_na += 1
                continue
            if node.status == ConstraintResult.PASS:
                m.total_pass += 1
                level_pass[depth] += 1
                weighted_sum += depth + 1
            else:
                m.total_fail += 1
            level_total[depth] += 1
            weight_total += depth + 1
    m.total_nodes = m.total_pass + m.total_fail + m.total_na
    if m.total_prompts > 0:
        m.strict_accuracy = m.strict_pass_count / m.total_prompts
    if m.total_pass + m.total_fail > 0:
        m.node_accuracy = m.total_pass / (m.total_pass + m.total_fail)
    if weight_total > 0:
        m.depth_weighted_score = weighted_sum / weight_total
    for lvl in sorted(level_total.keys()):
        total = level_total[lvl]
        passed = level_pass.get(lvl, 0)
        m.level_stats[lvl] = (passed, total)
        m.level_accuracy[lvl] = passed / total if total > 0 else 0.0
    for fmt in sorted(format_total.keys()):
        total = format_total[fmt]
        passed = format_pass.get(fmt, 0)
        m.format_stats[fmt] = (passed, total)
        m.format_accuracy[fmt] = passed / total if total > 0 else 0.0
    return m

def metrics_to_dict(m: BenchmarkMetrics) -> dict[str, Any]:
    return {'total_prompts': m.total_prompts, 'strict_accuracy': round(m.strict_accuracy, 4), 'strict_pass_count': m.strict_pass_count, 'node_accuracy': round(m.node_accuracy, 4), 'total_nodes': m.total_nodes, 'total_pass': m.total_pass, 'total_fail': m.total_fail, 'total_na': m.total_na, 'depth_weighted_score': round(m.depth_weighted_score, 4), 'level_accuracy': {str(k): round(v, 4) for (k, v) in m.level_accuracy.items()}, 'level_stats': {str(k): {'pass': v[0], 'total': v[1]} for (k, v) in m.level_stats.items()}, 'format_accuracy': {k: round(v, 4) for (k, v) in m.format_accuracy.items()}, 'format_stats': {k: {'pass': v[0], 'total': v[1]} for (k, v) in m.format_stats.items()}}
