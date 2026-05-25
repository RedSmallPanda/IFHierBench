from __future__ import annotations
import argparse
import dataclasses
import json
from pathlib import Path
import yaml
from sampler import ConstraintNode, Sampler, SPEC_PATH

def tree_to_dict(node: ConstraintNode) -> dict:
    d = dataclasses.asdict(node)
    d['children'] = [tree_to_dict(c) for c in node.children]
    return d

def build_full_prompt(task: str, constraint_text: str, context_text: str='') -> str:
    body = f'{task.strip()}\n{constraint_text.strip()}'
    ctx = (context_text or '').strip()
    if ctx:
        body += f'\n------\n{ctx}'
    return body

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', default='data/ifeval_tasks_sample.jsonl')
    ap.add_argument('--output', default='data/ifhierbench_sample.jsonl')
    ap.add_argument('--max-depth', type=int, default=3)
    ap.add_argument('--seed', type=int, default=2026)
    ap.add_argument('--samples-per-task', type=int, default=3, help='number of constraint trees to sample per input task')
    ap.add_argument('--print-first', type=int, default=5, help='print first N full results to stdout')
    args = ap.parse_args()
    spec = yaml.safe_load(Path(SPEC_PATH).read_text())
    tasks = [json.loads(l) for l in Path(args.input).read_text().splitlines() if l.strip()]
    print(f'[load] {len(tasks)} tasks  (×{args.samples_per_task} samples each)')
    outputs = []
    for (i, t) in enumerate(tasks):
        for s in range(args.samples_per_task):
            sampler = Sampler(spec, seed=args.seed + i * args.samples_per_task + s)
            (tree, constraint_text) = sampler.sample(max_depth=args.max_depth, genre=t['genre'], content_hints=t['content_hints'], task_text=t['task'], allowed_formats=t.get('allowed_root_formats'))
            context_obj = t.get('context') or {}
            context_text = context_obj.get('text', '') if context_obj.get('present') else ''
            row = {'id': f"{t['id']}_s{s}", 'task': t['task'], 'genre': t['genre'], 'root_format': tree.id.split('@')[0], 'context': context_obj, 'full_prompt': build_full_prompt(t['task'], constraint_text, context_text), 'constraint_tree': tree_to_dict(tree)}
            outputs.append(row)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open('w') as f:
        for row in outputs:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(f'[write] {len(outputs)} rows -> {out_path}')
    for row in outputs[:args.print_first]:
        print('\n' + '=' * 78)
        print(f"id={row['id']}  genre={row['genre']}  root={row['root_format']}")
        print('=' * 78)
        print('\n--- FULL PROMPT ---')
        print(row['full_prompt'])
        print('\n--- CONSTRAINT TREE (checker nodes) ---')
        _print_tree_dict(row['constraint_tree'], 0)

def _print_tree_dict(node: dict, indent: int) -> None:
    prefix = '  ' * indent + '- '
    tag = node.get('checker') or node['id']
    params = f"  params={node['checker_params']}" if node.get('checker_params') else ''
    print(prefix + tag + params)
    for c in node.get('children', []):
        _print_tree_dict(c, indent + 1)
if __name__ == '__main__':
    main()
