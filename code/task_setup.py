from __future__ import annotations
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from tqdm import tqdm
try:
    from openai import OpenAI
except ImportError:
    sys.stderr.write('pip install openai tqdm\n')
    raise
GENRES = ['code_snippet', 'qa_answer', 'list_of_items', 'product_description', 'recipe', 'tutorial', 'essay', 'email_or_letter', 'data_record', 'comparison', 'creative_writing', 'summary']
RESPONSE_SCHEMA = {'type': 'object', 'properties': {'task': {'type': 'string', 'description': 'The underlying task in natural language, with ALL formatting, length, case, punctuation, and meta constraints removed. Keep only WHAT the user wants written, not HOW.'}, 'genre': {'type': 'string', 'enum': GENRES, 'description': 'Best-fit genre from the fixed list.'}, 'content_hints': {'type': 'object', 'properties': {'suggested_json_keys': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 10, 'maxItems': 25, 'description': "If the response were serialized as JSON, what top-level keys would naturally hold this task's content? Must be snake_case identifiers semantically tied to the task (e.g., ['name', 'price', 'features'] for a product). MANDATORY: return 10-25 plausible keys regardless of genre — even free-form prose tasks (essay, poem, story) could plausibly be wrapped in JSON like {'title','introduction','body','characters','setting','theme','conclusion',...}. The benchmark uses these to build hierarchical JSON-root constraints, so an empty pool kills that whole branch. Be creative."}, 'suggested_labels': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 6, 'maxItems': 15, 'description': "If the response used 'Label: content' sections, what short labels would naturally group its parts? (e.g., ['Ingredients', 'Instructions'] for a recipe). MANDATORY: return 6-15 plausible labels regardless of genre — even casual answers could be grouped (['Direct Answer','Reasoning','Caveats','Sources']). Empty pool kills the labeled-root branch."}, 'suggested_headings': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 10, 'maxItems': 20, 'description': "If the response used Markdown headings, what heading titles would naturally appear? (e.g., ['Overview', 'Key Features'] for a product description). MANDATORY: return 10-20 plausible heading titles regardless of genre — any task can be presented as a sectioned document. For a poem: ['Title','Opening Stanza','Imagery','Symbolism','Theme',...]. Empty pool kills the markdown nested-heading branch."}, 'suggested_keywords': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 50, 'maxItems': 100, 'description': "Words/phrases the response SHOULD plausibly contain — core domain terms of the task. Used to build 'response must include X' style constraints. Provide a LARGE, DIVERSE pool of 50-100 terms the answer might naturally use (e.g., for a vacuum review: ['battery', 'suction', 'filter', 'noise', 'cord', 'warranty', 'bagless', 'HEPA', 'dust', ...]). Include both common domain terms and specific vocabulary. A rich pool prevents the benchmark from sampling the same 2-3 words repeatedly and lets multiple constraints in the same prompt pick non-overlapping keywords."}, 'suggested_list_topic': {'type': 'string', 'description': "If the response were a list, what would the list be enumerating? (e.g., 'key features of the vacuum', 'steps to bake bread'). Return '' if a list is unnatural for this task."}}, 'required': ['suggested_json_keys', 'suggested_labels', 'suggested_headings', 'suggested_keywords', 'suggested_list_topic'], 'additionalProperties': False}, 'context': {'type': 'object', 'properties': {'present': {'type': 'boolean', 'description': "True iff the input prompt embeds inline material that the task operates ON (e.g., a sentence to rewrite, a paragraph to summarize, an email to reply to, a code block to refactor, a data record to describe). False if the prompt is a self-contained generative task like 'Write a poem about California.'"}, 'text': {'type': 'string', 'description': 'Verbatim copy of the inline material the task operates on. Empty string when present=false. Preserve original quoting, whitespace, and line breaks. Do NOT paraphrase or shorten.'}, 'kind': {'type': 'string', 'enum': ['sentence', 'paragraph', 'passage', 'email', 'message', 'code', 'data', 'list', 'other', 'none'], 'description': "Categorical label for the extracted material. Use 'none' when present=false. 'sentence' for a single sentence, 'paragraph' for one paragraph, 'passage' for multi-paragraph text, 'email'/'message' for correspondence, 'code' for source code, 'data' for tables / key-value records, 'list' for an enumerated list, 'other' otherwise."}}, 'required': ['present', 'text', 'kind'], 'additionalProperties': False, 'description': 'Inline content the task acts on. Many IFEval prompts include a passage / sentence / email and instruct the model to summarize / rewrite / translate it. The benchmark needs this material attached to the task so downstream renderings remain self-sufficient.'}, 'original_constraints_removed': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Each removed constraint quoted verbatim.'}, 'allowed_root_formats': {'type': 'array', 'items': {'type': 'string', 'enum': ['string', 'json', 'list', 'markdown', 'labeled']}, 'minItems': 1, 'description': 'Subset of {string, json, list, markdown, labeled} that would feel natural as the response shape for THIS specific task. Must include at least one. The benchmark picks one to wrap the task in. EXCLUDE any format that would create a semantically absurd output (e.g., a poem as a JSON object, an email as a JSON array, prose narrative as a labeled block). Include at least 2 when reasonable so the benchmark has variety, but never include a format that produces nonsense for this content.'}}, 'required': ['task', 'genre', 'content_hints', 'context', 'original_constraints_removed', 'allowed_root_formats'], 'additionalProperties': False}
CONTEXT_ONLY_SCHEMA = {'type': 'object', 'properties': {'context': RESPONSE_SCHEMA['properties']['context']}, 'required': ['context'], 'additionalProperties': False}
SYSTEM_PROMPT = 'You annotate prompts for a constraint-following benchmark.\n\nYour job for EACH input prompt:\n1. Strip from the prompt EVERY token that pins the response\'s shape, length, count, format, medium, case, punctuation, or scaffold layout, leaving ONLY a bare content goal in `task`. Specifically remove:\n   * EVERY explicit count or number that bounds output structure ("five Q&A      pairs", "two paragraphs", "exactly 3 sections", "at least 100 words",      "in 200 characters").\n   * EVERY format / medium / structure word ("as JSON", "in HTML", "Markdown      table", "bulleted list", "with headings", "in paragraphs", "wrapped in      quotes", "all caps", "in lowercase", "with the title in bold").\n   * EVERY scaffold / separator template / format example ("separated by ***",      "using the format: Q: ... A: ...", "indicated by: * example bullet").\n   * ALSO strip format names even when they appear as content nouns ("JSON      schema", "HTML page", "Markdown document", "XML file", "CSV table",      "YAML config", "SQL query"). Rephrase the task so the content goal      stands alone WITHOUT naming any output format:\n       "Write a JSON schema for a user profile with name, email, age."        → "Describe a user profile structure with name, email, age."\n       "Generate an HTML page advertising a camera."        → "Write an advertisement for a camera."\n       "Produce a Markdown tutorial on sorting."        → "Explain how to sort a list."\n     The format intent is carried entirely by `allowed_root_formats` below;      `task` must never name a format, in any role (directive OR content noun).\n   The cleaned `task` reads like a plain content goal:\n     "Provide question-and-answer pairs."\n     "Write about banana peel biology."\n     "List limericks about people named Bill."\n   Keep genre / content-type nouns that are NOT format names (e.g.,    "advertisement", "poem", "recipe", "limerick", "email", "story") — these    describe what KIND of writing, not how it is rendered.\n2. Classify the task into exactly one of 12 genres.\n3. Propose domain-specific vocabulary (content_hints) that a constraint generator could plug into parameters like JSON key names, markdown heading titles, keyword requirements, etc. Hints must be semantically relevant to the task. ALL structural pools are MANDATORY (non-empty) regardless of genre — the benchmark wraps every task in JSON / Markdown / Labeled root variants for hierarchical testing, so empty pools kill entire benchmark branches.\n4. Detect inline `context`: material EMBEDDED IN THE PROMPT that the task operates ON, e.g., a sentence to rewrite, a passage to summarize, an email to reply to, a code snippet to refactor, a data row to describe, a list of items to reformat. If present, copy it VERBATIM into context.text (preserve quotes, line breaks, whitespace), set context.present=true, and pick the correct context.kind.\n\n   `context` is ONLY text-to-be-processed by the model. The following are NOT context and must NOT be extracted as one:\n   * A scaffold / format example / placeholder template ("* This is an example      bullet", "Q&A #1 *** Q&A #2", "{ key: <value>, ... }" skeleton).\n   * Format / structure instructions ("Put the names in bullet points",      "Respond in JSON").\n   * A repetition or rephrasing of the task itself.\n   If the only embedded material is scaffold / instructions / task repetition, set context.present=false, text=\'\', kind=\'none\'. Self-contained generative prompts (\'Write a poem about California\', \'Suggest startup ideas\') also have no context.\n5. List each removed constraint verbatim for audit.\n6. Decide `allowed_root_formats`: the subset of {string, json, list, markdown, labeled} that would feel natural as the response shape for THIS task. Use these definitions:\n   * "string" — free prose, no enforced structure. Natural for poems,      lyrics, short open-ended answers, single-sentence rewrites, emails      written as natural correspondence, stories.\n   * "markdown" — sectioned document with headings + paragraphs. Natural      for essays, tutorials, articles, multi-section answers, anything      that benefits from headings.\n   * "list" — the response is fundamentally an enumeration of items      (rendered as a JSON array). Natural when the answer IS a list of      options / suggestions / names / steps / ingredients.\n   * "json" — structured data with named fields. Natural for data      records, product specs, schemas, comparisons with multiple      attributes, anything where keyed access matters.\n   * "labeled" — sections written as "Label: content". Natural for      recipes (Ingredients / Instructions), structured Q&A, parts of an      analysis (Pros / Cons / Verdict).\n\n   EXCLUDE any format that would feel absurd for this prompt\'s content. A poem must NOT allow "json" or "labeled". An email reply must NOT allow "list" or "json". A pure data-extraction task probably EXCLUDES "string". Include at least 2 formats when reasonable so the benchmark has variety, but never include a format that produces nonsense.\n\n   SPECIAL CASE — content intrinsically tied to one format: if the original prompt described content that IS a specific format (e.g., "Write a JSON schema...", "Generate an HTML page...", "Produce a Markdown tutorial..."), the format name has been stripped from `task` per rule 1, but the format intent must be preserved here. Set `allowed_root_formats` to that single format only (e.g., `["json"]` for the schema task, `["markdown"]` for the HTML / Markdown tutorial). Overriding the "at least 2 formats" guideline is correct in this case.\n\nRules:\n- `task` must be a standalone, well-formed instruction — the benchmark will append   NEW formatting / count / structural constraints onto it, so it must not dictate   any of those itself. Reject any task that still contains "exactly N", "as JSON",   "in bullet points", "wrapped in quotes", "in paragraphs", etc.\n- The `task` and the `context` are SEPARATE: `task` describes what to do (e.g.,   \'Rewrite the sentence in an unusual style.\'); `context` holds the material to   do it on. Do not concatenate them, do not paraphrase the context, and never   put a scaffold / format example into context — only real text-to-be-processed.\n- Pool sizes (larger is better — the benchmark samples without replacement).   ALL pools below are MANDATORY for every genre.\n    * suggested_keywords:   50–100 items (cover common terms + specific       vocabulary; benchmark samples without replacement across ALL constraints)\n    * suggested_json_keys:  10–25 items (snake_case; even prose tasks can be       wrapped in JSON like {\'title\',\'intro\',\'body\',\'characters\',\'theme\',...})\n    * suggested_headings:   10–20 items (any task can be sectioned; for a       poem use [\'Title\',\'Opening Stanza\',\'Imagery\',\'Symbolism\',\'Theme\',...])\n    * suggested_labels:     6–15 items (even casual answers can be grouped       into [\'Direct Answer\',\'Reasoning\',\'Caveats\',\'Sources\',...])\n- For `creative_writing` and `qa_answer`: do NOT skip structural pools.   Imagine how a structured rewrite of the response would look and populate   the keys / labels / headings accordingly. Empty pools are a bug.\n'
CONTEXT_ONLY_SYSTEM_PROMPT = 'You inspect prompts from an instruction-following benchmark and extract the inline material (if any) that the prompt\'s task operates on.\n\nDefinitions:\n- "Inline context" is material EMBEDDED IN THE PROMPT that the task acts on: a sentence to rewrite, a paragraph to summarize, an email to reply to, a code snippet to refactor, a data row to describe, a list to reformat.\n- It is NOT the task instruction itself, NOT formatting/length/style constraints, and NOT a topic name. \'Write a poem about California\' has NO inline context (California is a topic, not embedded material).\n\nDecision rules:\n- If the prompt contains a quoted span, a paragraph after a colon/newline, or otherwise-embedded material that the imperatives (\'rewrite\', \'summarize\', \'translate\', \'reply to\', \'refactor\', \'paraphrase\', \'continue\', \'critique\', \'analyze\', \'describe\', \'expand\', \'shorten\', etc.) operate on: context.present=true, context.text=<verbatim copy>, context.kind=<best label>.\n- Otherwise: context.present=false, context.text=\'\', context.kind=\'none\'.\n\nPreserve the extracted text byte-for-byte. Do not strip surrounding quotes if the original prompt included them — keep them in `text` so downstream consumers can re-render the prompt accurately.\n'
USER_TEMPLATE = 'Prompt to annotate:\n\n"""\n{prompt}\n"""\n\nReturn ONLY valid JSON matching the schema.\n'

def prompt_id(prompt: str) -> str:
    return hashlib.sha1(prompt.encode('utf-8')).hexdigest()[:12]

def load_done(output_path: Path) -> set[str]:
    if not output_path.exists():
        return set()
    done = set()
    for line in output_path.read_text().splitlines():
        try:
            done.add(json.loads(line)['id'])
        except Exception:
            pass
    return done

def load_existing_rows(output_path: Path) -> list[dict]:
    if not output_path.exists():
        return []
    rows: list[dict] = []
    for line in output_path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
    return rows

def call_llm(client: OpenAI, model: str, prompt: str, retries: int=3) -> dict:
    last_err = None
    for attempt in range(retries):
        try:
            resp = client.chat.completions.create(model=model, messages=[{'role': 'system', 'content': SYSTEM_PROMPT}, {'role': 'user', 'content': USER_TEMPLATE.format(prompt=prompt)}], response_format={'type': 'json_schema', 'json_schema': {'name': 'ifeval_task_extraction', 'strict': True, 'schema': RESPONSE_SCHEMA}})
            return json.loads(resp.choices[0].message.content)
        except Exception as e:
            last_err = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f'LLM failed after {retries} retries: {last_err}')

def call_llm_context_only(client: OpenAI, model: str, prompt: str, retries: int=3) -> dict:
    last_err = None
    for attempt in range(retries):
        try:
            resp = client.chat.completions.create(model=model, messages=[{'role': 'system', 'content': CONTEXT_ONLY_SYSTEM_PROMPT}, {'role': 'user', 'content': USER_TEMPLATE.format(prompt=prompt)}], response_format={'type': 'json_schema', 'json_schema': {'name': 'ifeval_context_extraction', 'strict': True, 'schema': CONTEXT_ONLY_SCHEMA}})
            return json.loads(resp.choices[0].message.content)
        except Exception as e:
            last_err = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f'context-only LLM failed after {retries} retries: {last_err}')

def iter_input(path: Path):
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        prompt = row.get('prompt') or row.get('instruction') or row.get('input')
        if not prompt:
            continue
        yield {'id': prompt_id(prompt), 'prompt': prompt}

def _augment_context_run(in_path: Path, out_path: Path, model: str, limit: int) -> None:
    if not out_path.exists():
        sys.stderr.write(f'--augment-context requires an existing output at {out_path}; none found. Run full extraction first.\n')
        sys.exit(2)
    rows = load_existing_rows(out_path)
    print(f'[augment] loaded {len(rows)} existing rows from {out_path}', file=sys.stderr)
    input_prompt_by_id: dict[str, str] = {}
    if in_path.exists():
        for r in iter_input(in_path):
            input_prompt_by_id[r['id']] = r['prompt']
    pending_idx = [i for (i, r) in enumerate(rows) if 'context' not in r or not isinstance(r.get('context'), dict)]
    if limit:
        pending_idx = pending_idx[:limit]
    print(f'[augment] {len(pending_idx)} rows missing `context`', file=sys.stderr)
    if not pending_idx:
        print('[augment] nothing to do', file=sys.stderr)
        return
    client = OpenAI()
    failures = 0
    for i in tqdm(pending_idx, desc='augmenting context', unit='row'):
        row = rows[i]
        prompt = row.get('prompt') or input_prompt_by_id.get(row.get('base_id', ''), '')
        if not prompt:
            sys.stderr.write(f"SKIP {row.get('id', '?')}: no prompt text available\n")
            failures += 1
            continue
        try:
            parsed = call_llm_context_only(client, model, prompt)
        except Exception as e:
            sys.stderr.write(f"SKIP {row.get('id', '?')}: {e}\n")
            failures += 1
            continue
        row['context'] = parsed['context']
    tmp_path = out_path.with_suffix(out_path.suffix + '.tmp')
    with tmp_path.open('w', encoding='utf-8') as fout:
        for r in rows:
            fout.write(json.dumps(r, ensure_ascii=False) + '\n')
    tmp_path.replace(out_path)
    print(f'[augment] wrote {out_path} ({len(rows)} rows, {len(pending_idx) - failures} contexts added, {failures} failures)', file=sys.stderr)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', required=True, help='Path to IFEval jsonl')
    ap.add_argument('--output', default='ifeval_tasks.jsonl')
    ap.add_argument('--model', default='gpt-5.4-2026-03-05')
    ap.add_argument('--limit', type=int, default=0, help='0 = no limit')
    ap.add_argument('--augment-context', action='store_true', help='Skip full extraction. Load the existing --output JSONL, find rows without a `context` field, and fill that field in (preserving task / genre / content_hints / original_constraints_removed).')
    args = ap.parse_args()
    in_path = Path(args.input)
    out_path = Path(args.output)
    if args.augment_context:
        _augment_context_run(in_path, out_path, args.model, args.limit)
        return
    done = load_done(out_path)
    print(f'[resume] {len(done)} already done in {out_path}', file=sys.stderr)
    client = OpenAI()
    rows = list(iter_input(in_path))
    if args.limit:
        rows = rows[:args.limit]
    variants = ['v1']
    pending = []
    for r in rows:
        for v in variants:
            vid = f"{r['id']}_{v}"
            if vid not in done:
                pending.append({'id': vid, 'base_id': r['id'], 'prompt': r['prompt'], 'variant': v})
    print(f'[plan] {len(pending)} (base × variants) entries to process', file=sys.stderr)
    with out_path.open('a', encoding='utf-8') as fout:
        for row in tqdm(pending, desc='extracting', unit='entry'):
            try:
                parsed = call_llm(client, args.model, row['prompt'])
            except Exception as e:
                sys.stderr.write(f"SKIP {row['id']}: {e}\n")
                continue
            out = {'id': row['id'], 'base_id': row['base_id'], 'variant': row['variant'], 'prompt': row['prompt'], **parsed}
            fout.write(json.dumps(out, ensure_ascii=False) + '\n')
            fout.flush()
    print(f'[done] output -> {out_path}', file=sys.stderr)
if __name__ == '__main__':
    main()
