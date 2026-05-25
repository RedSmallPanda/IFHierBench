from __future__ import annotations
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

def stage(name: str, argv: list[str]) -> None:
    print(f'\n=== {name} ===', flush=True)
    print(' '.join(argv), flush=True)
    result = subprocess.run(argv)
    if result.returncode != 0:
        sys.exit(f'{name} failed (exit code {result.returncode})')

def main() -> None:
    ap = argparse.ArgumentParser(description='Run the full benchmark-construction pipeline (task setup -> hierarchical sampling -> prompt construction) in one command.')
    ap.add_argument('--input', required=True, help='IFEval seed prompts (jsonl with a `prompt` field per line)')
    ap.add_argument('--output', required=True, help='final benchmark file to write (e.g. data.jsonl)')
    ap.add_argument('--workdir', default='construction_artifacts', help='directory for the intermediate tasks/benchmark files')
    ap.add_argument('--model', default='gpt-5.4-2026-03-05', help='LLM used by the task-setup step')
    ap.add_argument('--limit', type=int, default=0, help='cap on the number of seed prompts (0 = all)')
    ap.add_argument('--max-depth', type=int, default=3, help='maximum constraint-tree depth')
    ap.add_argument('--samples-per-task', type=int, default=3, help='constraint trees sampled per task')
    ap.add_argument('--seed', type=int, default=2026, help='random seed for sampling and prompt construction')
    args = ap.parse_args()

    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tasks = work / 'tasks.jsonl'
    benchmark = work / 'benchmark.jsonl'
    py = sys.executable

    stage('Stage 1/3  task setup preparation', [
        py, str(HERE / 'task_setup.py'),
        '--input', args.input, '--output', str(tasks),
        '--model', args.model, '--limit', str(args.limit),
    ])
    stage('Stage 2/3  hierarchical sampling', [
        py, str(HERE / 'build_benchmark.py'),
        '--input', str(tasks), '--output', str(benchmark),
        '--max-depth', str(args.max_depth),
        '--samples-per-task', str(args.samples_per_task),
        '--seed', str(args.seed),
    ])
    stage('Stage 3/3  prompt construction', [
        py, str(HERE / 'prompt_construction.py'),
        '--input', str(benchmark), '--output', args.output,
        '--seed', str(args.seed),
    ])
    print(f'\nDone. Final benchmark written to {args.output}', flush=True)

if __name__ == '__main__':
    main()
