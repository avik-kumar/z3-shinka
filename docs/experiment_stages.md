# z3alpha2 experiment stages

Fair progression from plain LLM evolution toward an MCTS/LLM hybrid on a **Stage-1-compatible** portfolio grammar (list of linear Then-arms), evaluated on custom Leipzig QF_NIA 150.

## Fixed across Shinka stages (current)

- Strategy shape: `portfolio_arms` = list of Then-chains of QF_NIA tactic names
- **No OrElse / TryFor / probes** in the Stage 1a/1b story (those belong to z3alpha Stage 2)
- Train: `data/qfnia_dev/train/benchmarks` (89 files); holdout `data/qfnia_dev/test/benchmarks` (61); per-arm budget 10s; objective = solve rate
- Mutation model: `qwen/qwen3-coder-next` at temperature 0.2
- `embedding_model=None` for Stage 1a (novelty is a later orthogonal lever)

## Stage table

| Stage | What you add | What it is *not* | What it allows you to show |
|-------|----------------|------------------|----------------------------|
| **1a — virtual-union portfolio** | Mutate list of short Then-arms; fitness = **virtual OR** of independent full-timeout arm runs (early-stop after first solve); `jobs=1` | Not true parallel `par-or`; no coverage feedback; no OrElse | Can Shinka invent complementary multi-arm sets under clean Stage-1 grammar? |
| **1b — coverage feedback** (planned) | Same grammar + leftover-instance / per-arm unique-solve hints into mutation context | Still not MCTS; not OrElse | Complements like z3alpha greedy cover without coding greedy into Shinka — see [`stage1b_coverage_feedback.md`](stage1b_coverage_feedback.md) |
| **2 — novelty / diversity** (planned) | Embeddings + effective similarity threshold / novelty LLM | Still unguided on domain coverage | Generic Shinka diversity vs plain mutate–score |
| **3 — richer domain fitness** (planned) | Stronger domain signals beyond 1b leftovers | Not tree search | Domain-aware outer evolution |
| **4 — MCTS/LLM hybrid** (planned) | UCT (+ priors) over Stage-1 and/or Stage-2 grammars | Not wrap EvolutionRunner | Targeted search vs outer evolution |

**Implemented today:** Stage **1a** only (`examples/z3_strategy/`).

## Stage 1a details

- Entry: `python examples/z3_strategy/run_evo.py`
- Seed: `[["simplify", "smt"]]`
- Caps: at most **4 arms**, **5 tactics** per arm
- Fitness: each arm alone at full 10s; instance solved if any arm solves; stop further arms after first success
- `MAX_PARALLEL_JOBS = 1` — prior OrElse Leipzig run showed **±3 solves** on an identical portfolio under `jobs=4`; Stage 1a prioritizes stable scores
- True Z3 deploy check (not used in evolution):  
  `python examples/z3_strategy/evaluate.py --program_path … --deploy-par-or`  
  → `z3.ParOr` + `fail-if-undecided`, shared 10s wall; writes under `…/deploy_par_or`

## Why not OrElse for Stage 1

z3alpha **Stage 1** finds linear chains and combines them with **`(par-or …)`** (greedy virtual cover).  
z3alpha **Stage 2** builds branched strategies with **`(or-else (try-for …) …)`** and probes.

An earlier Shinka baseline mirrored Stage 2 with OrElse + equal TryFor slices. That starved early arms, mixed timeout noise with search, and did **not** match the Stage-1 portfolio question. Stage 1a steps away from OrElse and uses **virtual union** of independent arm evals instead. Historical OrElse Leipzig / AProVE Then-only `results_*` dirs remain on disk only.

## Embedding note (later rung)

With `embedding_model=None`, Shinka skips code embeddings and novelty rejection. Default `code_embed_sim_threshold=1.0` barely rejects even when embeddings are on — a later novelty stage must lower it.

## Code pointers

- Package: [`examples/z3_strategy/`](../examples/z3_strategy/)
- Task YAML: [`configs/task/z3_strategy.yaml`](../configs/task/z3_strategy.yaml)
- Stage 1b design: [`stage1b_coverage_feedback.md`](stage1b_coverage_feedback.md)
