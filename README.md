# IFHierBench

Code and data for **IFHierBench**, a benchmark for evaluating large language models on **hierarchical instruction following**: each prompt carries a tree of output constraints over the structure of the response (depth 0–3), and every constraint is verified by a deterministic Python checker (no LLM judge).

The repository is split into two packages: `code/` (the construction pipeline, the deterministic checker, the GPT runner, and the evaluation script) and `data/` (the released benchmark, `data/data.jsonl`, 600 prompts).

## Layout

```
README.md
requirements.txt
config.env.example
data/
  data.jsonl              # released benchmark: 600 prompts, 150 per depth (0-3)
code/
  run_construction.py     # one-command driver: runs the three construction stages end to end
  task_setup.py           # construction stage 1: task setup preparation
  sampler.py              # construction stage 2: hierarchical constraint-tree sampler (engine)
  build_benchmark.py      # construction stage 2: driver that samples a tree per task
  prompt_construction.py  # construction stage 3: render the tree into a prompt and merge siblings
  run_gpt.py              # run a GPT model over a benchmark file
  evaluate.py             # score model responses with the deterministic hierarchical checker
  hierarchical_checker/   # constraint registry, extractors, per-constraint checkers, tree evaluator
  format_spec.yaml        # root-format specification used by the sampler
```

## Data format

Each line of `data/data.jsonl` is one prompt with four fields:

- `id` — unique identifier for the prompt.
- `depth` — constraint-tree depth (0–3).
- `full_prompt` — the natural-language prompt sent to the model.
- `constraint_tree` — the nested constraint specification; the checker composes a per-prompt deterministic verifier from this tree.

## Installation

```bash
pip install -r requirements.txt
python -c "import nltk; nltk.download('punkt')"     # sentence tokenizer used by the checker
cp config.env.example config.env                    # then edit config.env and set OPENAI_API_KEY
source config.env
```

`OPENAI_API_KEY` is required by both the GPT runner and the task-setup step (which calls an LLM). Set `OPENAI_MODEL` to choose the model.

## Quick start: evaluate a model on the released benchmark

```bash
# 1. Run GPT over the benchmark
python code/run_gpt.py --input data/data.jsonl --output responses_gpt.jsonl --reasoning-effort high

# 2. Score the responses (prompt-level and instruction-level accuracy, overall and by depth)
python code/evaluate.py --eval-set data/data.jsonl --responses responses_gpt.jsonl --label gpt --output-summary scores.jsonl
```

`run_gpt.py` reads one prompt per line from `--input`, queries the model, and writes responses to `--output`. `evaluate.py` runs the per-prompt deterministic checker derived from each constraint tree and reports accuracy.

## Reproducing benchmark construction

The benchmark is produced from IFEval seed prompts in three stages. The final set is already provided as `data/data.jsonl`, so these steps are only needed to regenerate or extend it.

The stage-1 input `ifeval.jsonl` is the IFEval seed set (one prompt per line under the key `prompt`), available as the `google/IFEval` dataset on Hugging Face or as `instruction_following_eval/data/input_data.jsonl` in the google-research repository.

Run the whole pipeline in one command with `run_construction.py`, which chains the three stages and writes a final benchmark in the same format as the released `data/data.jsonl`:

```bash
python code/run_construction.py --input ifeval.jsonl --output data/data.jsonl
```

The three stages run in sequence: **task setup preparation** strips the output constraints from each seed, mines a per-task vocabulary pool, and assigns a genre with its admissible root formats; **hierarchical sampling** grows a constraint tree per task under a depth budget, gated by a sibling-conflict matrix, with parameters resolved to be feasible by construction; **prompt construction** renders each constraint through a template, merges compatible sibling constraints into compact sentences, and emits the final benchmark.

Each prompt ships with its constraint tree; `hierarchical_checker` composes a per-prompt deterministic checker from the tree and verifies a response scope by scope, where a container passes only if every child passes on its own slice.

## Metrics

Following IFEval, `evaluate.py` reports two strict accuracy metrics:

- **Prompt-level accuracy**: a response is correct only when every constraint in its tree passes.
- **Instruction-level accuracy**: the fraction of individual constraints that pass.

Both are reported overall and stratified by constraint-tree depth.
