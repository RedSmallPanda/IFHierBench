from __future__ import annotations
import argparse
import json
from collections import Counter
from pathlib import Path
from hierarchical_checker.merge.renderer import rewrite_prompt

def _short(checker_id: str) -> str:
    return checker_id.replace('ifeval.', '')

def run(input_path: Path, output_path: Path, seed: int) -> dict:
    rows = [json.loads(l) for l in input_path.open()]
    stats: Counter[str] = Counter()
    template_use: Counter[tuple[str, ...]] = Counter()
    rows_with_merge = 0
    size_dist: Counter[int] = Counter()
    cfb_by_checker: Counter[str] = Counter()
    cfb_hit_by_checker: Counter[str] = Counter()
    rows_with_cfb = 0
    cfb_entities_total = 0
    cfb_entities_merged = 0
    out_rows = []
    for row in rows:
        (new_prompt, decisions, cfb_decisions) = rewrite_prompt(row, seed=seed)
        out_rows.append({'depth': row['depth'], 'full_prompt': new_prompt, 'constraint_tree': row['constraint_tree']})
        stats['sites_total'] += len(decisions)
        stats['sites_bernoulli_hit'] += sum((1 for d in decisions if d.bernoulli_hit))
        n_merged = sum((1 for d in decisions if d.chosen_template_key is not None))
        stats['sites_merged'] += n_merged
        if n_merged > 0:
            rows_with_merge += 1
        for d in decisions:
            if d.chosen_template_key:
                template_use[d.chosen_template_key] += 1
                size_dist[len(d.chosen_template_key)] += 1
        for cd in cfb_decisions:
            cfb_by_checker[cd.parent_checker] += 1
            if cd.merged:
                cfb_hit_by_checker[cd.parent_checker] += 1
            cfb_entities_total += cd.n_entities
            cfb_entities_merged += cd.n_entities_merged
        if any((cd.merged for cd in cfb_decisions)):
            rows_with_cfb += 1
        stats['cfb_sites_total'] += len(cfb_decisions)
        stats['cfb_sites_merged'] += sum((1 for cd in cfb_decisions if cd.merged))
    out_rows.sort(key=lambda r: r['depth'])
    with output_path.open('w') as mf:
        for new_id, r in enumerate(out_rows, start=1):
            rec = {'id': new_id, 'depth': r['depth'], 'full_prompt': r['full_prompt'], 'constraint_tree': r['constraint_tree']}
            mf.write(json.dumps(rec, ensure_ascii=False) + '\n')
    summary = {'input_rows': len(rows), 'rows_with_at_least_one_merge': rows_with_merge, 'rows_with_at_least_one_cfb_merge': rows_with_cfb, 'sites_total': stats['sites_total'], 'sites_bernoulli_hit': stats['sites_bernoulli_hit'], 'sites_merged': stats['sites_merged'], 'merges_by_template_size': dict(size_dist), 'top_templates_used': [{'checkers': tuple((_short(c) for c in k)), 'count': v} for (k, v) in template_use.most_common(15)], 'cfb_sites_total': stats['cfb_sites_total'], 'cfb_sites_merged': stats['cfb_sites_merged'], 'cfb_entities_total': cfb_entities_total, 'cfb_entities_merged': cfb_entities_merged, 'cfb_eligible_by_parent': dict(cfb_by_checker), 'cfb_merged_by_parent': dict(cfb_hit_by_checker)}
    return summary

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', required=True, type=Path)
    ap.add_argument('--output', required=True, type=Path)
    ap.add_argument('--seed', type=int, default=2026)
    args = ap.parse_args()
    summary = run(args.input, args.output, args.seed)
    print(json.dumps(summary, indent=2))
if __name__ == '__main__':
    main()
