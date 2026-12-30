# Implementation plan

Status: planning document for the coding agent. Do not treat this file as permission to start the Ha Lab runs.

## Constraint

Avik does not want to write or debug code on the Ha Lab PC. That machine is Ubuntu.

Workflow:

1. Write and test all code in the local development workspace.
2. Push the finished code.
3. Later, on the Ha Lab PC, pull that code and run the prepared commands.
4. Copy results off the Ha Lab PC.

The Ha Lab PC should not need a code editor, path edits, or a development loop. Machine-specific absolute paths, including old Windows paths, are not allowed. Secrets stay out of git. `OPENROUTER_API_KEY` is read from the environment or a local `.env`.

## What the code must support

The paper comparison needs four runners that emit the same result shape:

1. Raw ShinkaEvolve 1A, with no prior context of solved instances.
2. Raw ShinkaEvolve 1B, with prior context of solved instances.
3. Plain UCT from Z3 Alpha, with no LLM prior.
4. LLM-guided PUCT, the proposed method.

Each runner needs a small smoke option and a full Leipzig 150 path. Each runner writes a timestamped output folder that is easy to copy.

## Dataset

1. **Dev split (authoritative):** `data/qfnia_dev/` — flat `train/benchmarks/` (89) and `test/benchmarks/` (61), plus `manifest.csv` and `split_summary.json`. Evolution uses train only; test is holdout scoring.
2. **Install:** place frozen `data/qf_nia_leipzig_150/` (`train/`, `train2/`, `test/`, `manifest.csv`), then `python examples/z3_strategy/install_qfnia_dev.py [--remove-source]`. Validates 89+61=150 and disjoint basenames.
3. **No full FastSMT download on cloud dev** — `download_fastsmt_benchmarks.sh` / ETH tarball are evaluation-PC only. `resample_leipzig_150.py` documents legacy `DEFAULT_DATASET` under `../z3alpha/data/custom/` for audit recovery.
4. Verify `train_hash` / `test_hash` against `split_summary.json` before paper-shaped runs.

## Baseline and method work

### ShinkaEvolve 1A

Stage 1a already exists on branch `cursor/cloud-agent-1794510180990-dxg4a`: virtual-union Then-arm portfolios, 10 second per-arm timeout, `MAX_PARALLEL_JOBS = 1`, model `qwen/qwen3-coder-next`. Wrap it in the shared runner so it prints commit, Z3 version, timeout, job count, and dataset hash, and writes the standard result record.

### ShinkaEvolve 1B

Stage 1b is designed and not implemented. Keep the 1A grammar and virtual-union score. Add LLM-visible context of solved and unsolved instances, and optionally per-arm unique solves. Log the feedback that was shown. See `docs/stage1b_coverage_feedback.md`.

### Plain UCT

Use Z3 Alpha on branch `llm`. Entry point is `python -m z3alpha.synthesize <experiment.json>` without `--llm-prior`. Add a config that points at the frozen Leipzig 150, with timeout 10. The existing `data/ijcai24/configs/synthesis/leipzig.json` points at the full Leipzig tree, so it is not the paper config.

### LLM-guided PUCT

Same Z3 Alpha entry, with `--llm-prior`. This is the proposed method. Give it its own frozen-150 config and the same result collector as the baselines.

## Shared run configuration

One standardized config covers:

- frozen dataset path and manifest hash
- 10 second timeout
- sequential evaluation, `jobs = 1`, unless a repeatability check shows otherwise
- the same repeat count for every method
- the same budget rule for every method
- model and temperature for every LLM method

A runner refuses to start if the checkout has uncommitted edits.

## Result collector

Write one collector that reads each runner's output and produces the paper table fields: solved, PAR10, budget used, wall time, LLM calls, mean and spread. Also keep per-instance solve times so the stability check can be repeated.

## Local verification before any Ha Lab pull

Do this in the development workspace:

1. Verify the frozen dataset hash.
2. Smoke each runner on a few instances.
3. Re-score one fixed strategy several times and record per-instance times.
4. Confirm a clean checkout can run the prepared commands with no path edits.

Only after that push is the Ha Lab step: pull, set the API key, run the prepared commands, and copy the output folder off the machine.

## Order of work

1. Recover the frozen 150 and the sampler.
2. Add the shared dataset check and result shape.
3. Wrap Stage 1a.
4. Implement and wrap Stage 1b.
5. Add the Z3 Alpha UCT and LLM-PUCT configs for the frozen 150.
6. Add the collector and the repeatability check.
7. Smoke locally, then push a pull-and-run bundle for the Ubuntu Ha Lab PC.

## Still unset

Repeat count, the shared budget unit, the budget value, and whether MCTS deploys `(par-or ...)` or a single linear strategy. Those choices belong in the paper plan before the final standardized config is frozen.
