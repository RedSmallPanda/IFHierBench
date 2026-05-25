from __future__ import annotations
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from hierarchical_checker import build_evaluator
from hierarchical_checker.core import ConstraintNode, ConstraintResult, NodeResult

def dict_to_tree(d: dict) -> ConstraintNode:
    return ConstraintNode(id=d['id'], description=d.get('description', ''), source=d.get('source'), extractor=d.get('extractor'), extractor_params=d.get('extractor_params') or {}, checker=d.get('checker'), checker_params=d.get('checker_params') or {}, quantifier=d.get('quantifier'), children=[dict_to_tree(c) for c in d.get('children', [])])

def all_pass(r: NodeResult) -> bool:
    if r.status == ConstraintResult.FAIL:
        return False
    return all((all_pass(c) for c in r.children))

def walk_leaves(r: NodeResult):
    if not r.children:
        yield r
    for c in r.children:
        yield from walk_leaves(c)

def walk_all(r: NodeResult):
    yield r
    for c in r.children:
        yield from walk_all(c)

def strip_depth(node_id: str) -> str:
    return node_id.split('@', 1)[0]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--eval-set', default='data/ifhierbench_eval800.jsonl')
    ap.add_argument('--responses', required=True)
    ap.add_argument('--label', default=None, help='display label for this model')
    ap.add_argument('--output-summary', default=None, help='optional path to dump per-row pass/fail')
    args = ap.parse_args()
    label = args.label or Path(args.responses).stem
    eval_rows = {json.loads(l)['id']: json.loads(l) for l in Path(args.eval_set).read_text().splitlines() if l.strip()}
    resp_rows = [json.loads(l) for l in Path(args.responses).read_text().splitlines() if l.strip()]
    ev = build_evaluator()
    n_total = 0
    n_error = 0
    n_eval_crash = 0
    n_all_pass = 0
    by_depth_total: Counter = Counter()
    by_depth_pass: Counter = Counter()
    leaf_pass = 0
    leaf_fail = 0
    leaf_na = 0
    fail_by_ck: Counter = Counter()
    pass_by_ck: Counter = Counter()
    leaves_by_depth: defaultdict[int, Counter] = defaultdict(Counter)
    per_row_results: list[dict] = []
    for resp in resp_rows:
        rid = resp['id']
        if rid not in eval_rows:
            continue
        depth = eval_rows[rid].get('depth', -1)
        n_total += 1
        by_depth_total[depth] += 1
        if 'error' in resp or 'response' not in resp:
            n_error += 1
            per_row_results.append({'id': rid, 'depth': depth, 'all_pass': False, 'error': resp.get('error')})
            continue
        tree = dict_to_tree(eval_rows[rid]['constraint_tree'])
        try:
            result = ev.evaluate(tree, resp['response'])
        except Exception as e:
            n_eval_crash += 1
            per_row_results.append({'id': rid, 'depth': depth, 'all_pass': False, 'eval_error': str(e)})
            continue
        ap_flag = all_pass(result)
        if ap_flag:
            n_all_pass += 1
            by_depth_pass[depth] += 1
        for leaf in walk_leaves(result):
            ck = strip_depth(leaf.node_id)
            leaves_by_depth[depth][leaf.status.value] += 1
            if leaf.status == ConstraintResult.PASS:
                leaf_pass += 1
                pass_by_ck[ck] += 1
            elif leaf.status == ConstraintResult.FAIL:
                leaf_fail += 1
                fail_by_ck[ck] += 1
            else:
                leaf_na += 1
        per_row_results.append({'id': rid, 'depth': depth, 'all_pass': ap_flag})
    print('=' * 76)
    print(f'Model: {label}    rows: {n_total}   errors: {n_error}   eval_crash: {n_eval_crash}')
    print('=' * 76)
    if n_total:
        print(f'  Strict pass rate (ALL-PASS): {n_all_pass}/{n_total} = {100 * n_all_pass / n_total:.2f}%')
    print(f'\n--- By depth ---')
    print(f"  {'depth':<8}{'all-pass':<14}{'count':<8}{'rate':<10}")
    for d in sorted(by_depth_total):
        tot = by_depth_total[d]
        p = by_depth_pass[d]
        rate = 100 * p / tot if tot else 0
        print(f'  {d:<8}{p:<14}{tot:<8}{rate:>6.2f}%')
    leaf_total = leaf_pass + leaf_fail + leaf_na
    print(f'\n--- Leaf-level ---  total={leaf_total}')
    if leaf_total:
        print(f'  PASS: {leaf_pass} ({100 * leaf_pass / leaf_total:.2f}%)')
        print(f'  FAIL: {leaf_fail} ({100 * leaf_fail / leaf_total:.2f}%)')
        print(f'  NA:   {leaf_na} ({100 * leaf_na / leaf_total:.2f}%)')
    print(f'\n--- Top 15 failing checkers ---')
    for (ck, cnt) in fail_by_ck.most_common(15):
        p = pass_by_ck.get(ck, 0)
        denom = p + cnt
        rate = 100 * p / denom if denom else 0.0
        print(f'  {ck:50s}  fail={cnt:5d}  pass={p:5d}  rate={rate:5.1f}%')
    print(f'\n--- Leaf PASS rate by depth ---')
    print(f"  {'depth':<8}{'PASS':<8}{'FAIL':<8}{'NA':<8}{'pass%':<8}")
    for d in sorted(leaves_by_depth):
        c = leaves_by_depth[d]
        (pp, ff, na) = (c.get('PASS', 0), c.get('FAIL', 0), c.get('NOT_APPLICABLE', 0))
        tot = pp + ff + na
        rate = 100 * pp / tot if tot else 0.0
        print(f'  {d:<8}{pp:<8}{ff:<8}{na:<8}{rate:>5.1f}%')
    if args.output_summary:
        Path(args.output_summary).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output_summary, 'w') as f:
            for r in per_row_results:
                f.write(json.dumps(r) + '\n')
        print(f'\n[write] per-row summary -> {args.output_summary}')
if __name__ == '__main__':
    main()
