# Z3 Strategy Synthesis with Shinka

Shinka is an LLM-driven evolutionary framework for improving programs over generations using mutation, selection, and evaluation feedback. This repository uses Shinka to evolve Z3 tactic portfolios for SMT-LIB solving. Official Shinka project: https://github.com/SakanaAI/ShinkaEvolve.

## Main work: Stage 1a virtual-union portfolios

Evolution mutates `portfolio_arms` in `examples/z3_strategy/initial.py` (list of short Then-chains). Fitness is **virtual union**: each arm runs alone at a full 10s timeout; the instance is solved if any arm solves; remaining arms stop after the first success. There is no OrElse/TryFor in Stage 1a. Embedding/novelty is off (`embedding_model=None`). `MAX_PARALLEL_JOBS=1` for stable benchmarking.

Seed: `portfolio_arms = [["simplify", "smt"]]`. Caps: 4 arms, 5 tactics per arm. Model: `qwen/qwen3-coder-next` at temperature 0.2 (`OPENROUTER_API_KEY` in repo-root `.env`).

Docs: [docs/experiment_stages.md](docs/experiment_stages.md) (ladder) and [docs/stage1b_coverage_feedback.md](docs/stage1b_coverage_feedback.md) (planned complementary feedback).

## Baseline

- Entry: `python examples/z3_strategy/run_evo.py`
- Train: `../z3alpha/data/custom/qf_nia_leipzig_150/benchmarks` (150 `.smt2`)
- `combined_score` = solve rate; `par10_avg` is logged, not the selection objective

## Startup

### 1) Install

```bash
uv venv --python 3.11
.venv\Scripts\activate
uv pip install -e .
```

### 2) Run Stage 1a

```bash
python examples/z3_strategy/run_evo.py
```

Smoke: `python examples/z3_strategy/run_evo.py --max_instances 5`.

### 3) Optional: true ParOr verify (not used in evolution)

```bash
python examples/z3_strategy/evaluate.py --program_path results_*/best/main.py --deploy-par-or
```

Writes under `…/deploy_par_or`. Uses `z3.ParOr` + `fail-if-undecided` with a shared 10s wall.

### 4) Holdout (optional)

```bash
python examples/z3_strategy/evaluate.py --program_path results_*/best/main.py --benchmark-dir ../z3alpha/data/ijcai24/benchmarks/fastsmt_benchmarks/qf_nia/AProVE/test
```

Do not evolve on holdout scores.

## Project TODO Checklist

- [x] Stage 1a virtual-union portfolio executor (no OrElse/TryFor); jobs=1; seed simplify+smt
- [x] `--deploy-par-or` verify path in evaluate.py
- [ ] Stage 1b coverage / leftover-instance feedback (see docs/stage1b_coverage_feedback.md)
- [ ] Novelty/embedding rung; MCTS/LLM hybrid (see docs/experiment_stages.md)
- [ ] Enforce generation-level synchronization for parent/archive selection
- [ ] WebUI / visualization workflow for runs
