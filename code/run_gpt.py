from __future__ import annotations
import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from openai import OpenAI
SYS_MSG = 'You are a helpful assistant. Follow ALL formatting requirements precisely.'

def call_one(client: OpenAI, model: str, prompt: str, effort: str) -> str:
    resp = client.chat.completions.create(model=model, messages=[{'role': 'system', 'content': SYS_MSG}, {'role': 'user', 'content': prompt}], reasoning_effort=effort)
    return resp.choices[0].message.content

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', required=True)
    ap.add_argument('--output', required=True)
    ap.add_argument('--model', default=os.environ.get('OPENAI_MODEL', 'gpt-5.4-2026-03-05'))
    ap.add_argument('--reasoning-effort', choices=['none', 'low', 'medium', 'high', 'xhigh'], default='high')
    ap.add_argument('--workers', type=int, default=6, help='Lower default than non-thinking; reasoning calls are slower and rate-limited more aggressively.')
    ap.add_argument('--retries', type=int, default=4)
    args = ap.parse_args()
    rows = [json.loads(l) for l in Path(args.input).read_text().splitlines() if l.strip()]
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done: set[str] = set()
    if out_path.exists():
        for line in out_path.read_text().splitlines():
            try:
                rec = json.loads(line)
                if 'response' in rec and rec.get('response'):
                    done.add(rec['id'])
            except Exception:
                pass
    print(f'[resume] {len(done)} already completed', file=sys.stderr)
    pending = [r for r in rows if r['id'] not in done]
    print(f'[plan] {len(pending)} rows  model={args.model}  effort={args.reasoning_effort}  workers={args.workers}', file=sys.stderr)
    client = OpenAI()
    write_lock = threading.Lock()
    counter = [0]

    def task(row):
        last_err = None
        for attempt in range(args.retries):
            try:
                resp = call_one(client, args.model, row['full_prompt'], args.reasoning_effort)
                return {'id': row['id'], 'depth': row.get('depth'), 'response': resp}
            except Exception as e:
                last_err = e
                if attempt + 1 < args.retries:
                    time.sleep(min(30, 2 ** attempt))
                    continue
        return {'id': row['id'], 'depth': row.get('depth'), 'error': str(last_err)}
    with out_path.open('a', encoding='utf-8') as fout, ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(task, r) for r in pending]
        for fu in as_completed(futs):
            res = fu.result()
            with write_lock:
                fout.write(json.dumps(res, ensure_ascii=False) + '\n')
                fout.flush()
                counter[0] += 1
                if counter[0] % 10 == 0 or counter[0] == len(pending):
                    tag = 'ok' if 'response' in res else 'ERR'
                    print(f"  [{counter[0]}/{len(pending)}] {tag} id={res['id']}", file=sys.stderr, flush=True)
    print(f'[done] -> {out_path}', file=sys.stderr)
if __name__ == '__main__':
    main()
