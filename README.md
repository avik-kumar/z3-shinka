# Z3 Strategy Synthesis with Shinka

Shinka is an LLM-driven evolutionary framework for improving programs over generations using mutation, selection, and evaluation feedback. This repository uses Shinka to evolve Z3 tactic strategies for SMT-LIB solving under strict time budgets. Official Shinka project: https://github.com/SakanaAI/ShinkaEvolve.

## Main Work: Z3 Strategy Evolution Task

This project evolves a solver strategy in `examples/z3_strategy/initial.py` by mutating the `EVOLVE-BLOCK` that defines ordered tactic composition. Each candidate is evaluated on SMT-LIB benchmark instances with fixed per-instance timeout constraints, and scored by solve rate and robustness.

The core approach is to keep a minimal baseline (`primary_tactics = ["smt"]`) and let the LLM discover stronger sequential tactic pipelines (Then composition) from a curated list of tactic building blocks. Evolution runs in generations, keeps an archive of useful programs, and exploits evaluation feedback to refine strategy quality.

**Dev dataset:** benchmark instances live under `data/qfnia_dev/train/benchmarks` (evolution / fitness) and `data/qfnia_dev/test/benchmarks` (holdout only). Install or refresh the split with `examples/z3_strategy/install_qfnia_dev.py` when that script is available (Phase 0).

The execution model enforces strict wall-clock limits per instance via subprocess timeout guards, while still allowing rich in-process tactic composition for actual solving. This keeps runs safe and bounded, while preserving flexibility for evolved strategy behavior.

## Baseline

- Baseline strategy starts with `primary_tactics = ["smt"]`
- Evolved programs modify tactic order/composition inside the `EVOLVE-BLOCK`
- Solver applies the evolved tactic pipeline before final solve checks

## Startup

### 1) Install

```bash
uv venv --python 3.11
.venv\Scripts\activate   # Linux/macOS: source .venv/bin/activate
uv pip install -e .
```

### Linux: `python` vs `python3`

Shinka’s local job launcher invokes `python` on `PATH`. On many Linux VMs only `python3` is installed. Either symlink `python` → `python3`, or prepend this repo’s shim (run from the repo root):

```bash
chmod +x scripts/shinka_python
export PATH="$(pwd)/scripts:$PATH"
ln -sf shinka_python scripts/python   # optional: expose as `python`
```

Use `python3` explicitly when running `run_evo.py` / `evaluate.py` by hand.

### 2) Run Z3 evolution

```bash
python examples/z3_strategy/run_evo.py
```

### 2b) Composition mode parameter

`run_evo.py` supports composition-mode flags:

```bash
# Default behavior (Then-only style)
python examples/z3_strategy/run_evo.py --simple-composition

# Advanced behavior (Then + OrElse + TryFor structures)
python examples/z3_strategy/run_evo.py --complex-composition
```

- `--simple-composition`: keeps evolution focused on sequential tactic pipelines.
- `--complex-composition`: allows richer fallback and timeout-aware strategy structures.

### 3) Evaluate train vs test / holdout

Evolution scores candidates on the **train** split by default (`examples/z3_strategy/run_config.py` → `TRAIN_BENCHMARK_DIR`).

```bash
# Train split (default) — writes results/shared_result.json with "split": "train"
python3 examples/z3_strategy/evaluate.py --program_path examples/z3_strategy/initial.py --split train

# Test holdout — writes shared_result.json and shared_result_test.json with "split": "test"
python3 examples/z3_strategy/score_holdout.py --program_path results_<run>/best/main.py --run_dir results_<run>
```

### 4) Inspect outputs

- New run artifacts are written to a `results_*` directory
- Candidate programs, metrics, and generation outputs are stored there

## Project TODO Checklist

- [ ] Enforce generation-level synchronization for parent/archive selection.
  - Ensure parent selection for generation `g+1` starts only after all jobs in generation `g` finish.
  - Enforce a strict parent-eligibility policy: a candidate is selectable only after full evaluation (e.g., 40/40 instances), or after an explicit, documented threshold policy.
  - Prevent partially evaluated candidates (e.g., 5/40) from entering parent/archive sampling.
  - Verify island-level scheduling cannot sample incomplete generation state.
  - Add clear logs proving generation barrier behavior and final evaluated-instance counts per candidate.

- [ ] Explore WebUI/visualization and define how to leverage it.
  - Validate current visualization flow against latest run artifacts.
  - Identify views to track patch quality, island progression, and novelty/diversity.
  - Document practical monitoring workflow for debugging stalled or low-quality runs.

- [x] Improve LLM mutation reliability pipeline.
  - Reduced repeated `No changes applied` failures by restoring stricter patch protocol defaults.
  - Added clearer mutation constraints in the task prompt to enforce executable EVOLVE-BLOCK changes.
  - Retained retry handling around transient `LLM response content was None` responses.

- [ ] Evaluate stronger LLM models than `openrouter/free` for mutation quality.
  - Shortlist candidate models for diff-style code editing reliability.
  - Run small A/B smoke tests on patch validity + score movement.
  - Choose a default model set and temperatures for stable evolution runs.

- [ ] Make evolution substantially more exploratory and strategy-aware (avoid tiny list edits only).
  - Increase mutation diversity so candidates are structurally different, not just `+ simplify` style increments.
  - Add family-aware strategy search (e.g., QF_NRA-focused pipelines with nonlinear/arithmetic tactics).
  - Extend strategy representation beyond only `primary_tactics` list (e.g., staged pipelines, conditional variants, tactic parameters).
  - Add novelty pressure and anti-duplicate checks so near-identical tactic lists are rejected.

- [ ] Scale validation: run larger generation and instance budgets.
  - Test longer runs (e.g., 40/60/100 generations) and compare stability vs. 20-generation baseline.
  - Test larger evaluation sets (e.g., 80/120 instances) and monitor solve-rate robustness.
  - Track runtime, failure patterns, and best-score progression under larger budgets.
