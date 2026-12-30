# z3alpha UCT / PUCT on `qf_nia_dev`

[z3alpha](https://github.com/avik-kumar/z3alpha) (branch **`llm`**) runs stage-1 linear MCTS on the **train** split only. Holdout **test** scoring is a separate export step, mirroring Shinka.

## Prerequisites

| Variable | Purpose |
|----------|---------|
| `Z3ALPHA_ROOT` | Clone of `avik-kumar/z3alpha` @ `llm` (default: `/agent/repos/z3alpha`) |
| `Z3_SHINKA_ROOT` | This repository (auto-set by `scripts/run_z3alpha_*.sh`) |
| Train / test dirs | `data/qf_nia_dev/train/benchmarks`, `data/qf_nia_dev/test/benchmarks` |

Until Phase 0 installs the full Leipzig dev split (**89 train / 61 test**), the repo may ship a smaller **provisional** smoke slice only. Phase 0 must **replace** that tree; do not keep the smoke slice as canonical.

Install z3alpha once:

```bash
cd "$Z3ALPHA_ROOT"
pip install -e .
```

Ensure `z3` is on `PATH` (`pip install z3-solver` provides `~/.local/bin/z3`).

PUCT (`--llm-prior`) needs `OPENROUTER_API_KEY` or `OPENAI_API_KEY` (optional: `Z3ALPHA_LLM_MODEL`, `Z3ALPHA_LLM_BASE_URL`).

## Upstream CLI (mapped)

| Goal | Command |
|------|---------|
| Synthesis (JSON config) | `python -m z3alpha.synthesize <config.json>` |
| Stage-1 portfolio only (no stage-2) | add `--parallel` / `-p` |
| Plain UCT | default MCTS (no flag) |
| PUCT + LLM priors | `--llm-prior` |
| Override exploration | `--c-uct <float>` |
| Repro seed | `--random-seed <int>` |

Experiment JSON fields match `z3alpha.config.ExperimentConfig`: `logic`, `train_dir`, `timeout` (seconds per benchmark), `mcts_sims`, `branched_sims`, `max_ln_strategies`, optional `parent_log_dir`, `z3path`.

Templates: `experiments/qfnia_dev_uct.json`, `experiments/qfnia_dev_puct.json` (paths filled by `prepare_experiment.py`).

## Launchers

From repo root:

```bash
export Z3ALPHA_ROOT=/path/to/z3alpha
./scripts/run_z3alpha_uct.sh
./scripts/run_z3alpha_puct.sh
```

Each script:

1. Copies `env_config.cloud.json` → `$Z3ALPHA_ROOT/env_config.json` (2 workers, no pinned `z3_version`).
2. Runs `python -m z3alpha.synthesize` with `--parallel` on the train slice.
3. Writes `shared_result` JSON via `examples/z3_strategy/z3alpha_export.py` (train from CSVs, test by evaluating `synthesized_strategy.txt` on holdout).

Artifacts land under `.cache/z3alpha_runs/{uct,puct}/shared_result_{train,test}.json`.

## `shared_result` export

```bash
python examples/z3_strategy/z3alpha_export.py \
  --run-dir "$Z3ALPHA_ROOT/../.cache/..." \
  --split train \
  --method uct_mcts \
  -o shared_result_train.json

python examples/z3_strategy/z3alpha_export.py \
  --run-dir <same> \
  --split test \
  --method uct_mcts \
  -o shared_result_test.json
```

Methods: `uct_mcts` (`prior_context=false`) or `puct_mcts` (`--prior-context` when LLM priors were enabled).

Schema: `examples/z3_strategy/result_schema.py` (`method`, `split`, `dataset_hash`, `solver_evaluation_count`, per-instance `arm_results`).

## Outputs in a z3alpha run directory

- `linear_strategy_summary.csv` — strategies found in stage 1
- `linear_strategy_per_benchmark.csv` — per-strategy per-instance Z3 outcomes
- `linear_selected_strategies.csv` — greedy portfolio shortlist
- `synthesized_strategy.txt` — final `(par-or …)` strategy (`--parallel` mode)
- `llm_prior_qa.log` — present when `--llm-prior` was used

Arm-cache sharing with Shinka uses the same `(dataset_hash, z3_version, timeout_ms, tactic_chain)` key (`result_schema.sha256_benchmark_dir`); wiring z3alpha evals into `arm_cache.py` is follow-up work.