from .core import ConstraintResult, ConstraintNode, NodeResult, TreeEvaluator
from .extractors import get_extractor_registry
from .checkers import get_checker_registry
from .serialization import tree_to_json, tree_from_json, node_to_dict, dict_to_node, result_to_json, result_from_json
from .metrics import compute_metrics, BenchmarkMetrics, metrics_to_dict
__all__ = ['ConstraintResult', 'ConstraintNode', 'NodeResult', 'TreeEvaluator', 'get_extractor_registry', 'get_checker_registry', 'tree_to_json', 'tree_from_json', 'node_to_dict', 'dict_to_node', 'result_to_json', 'result_from_json', 'compute_metrics', 'BenchmarkMetrics', 'metrics_to_dict']

def build_evaluator() -> TreeEvaluator:
    return TreeEvaluator(get_extractor_registry(), get_checker_registry())
