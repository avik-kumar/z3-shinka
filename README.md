# Z3 Strategy Synthesis with Shinka

Shinka is an LLM-driven evolutionary framework for improving programs over generations using mutation, selection, and evaluation feedback. This repository uses Shinka to evolve Z3 tactic strategies for SMT-LIB solving under strict time budgets. Official Shinka project: https://github.com/SakanaAI/ShinkaEvolve.

## Main Work: Z3 Strategy Evolution Task

This project evolves a solver strategy in `examples/z3_strategy/initial.py` by mutating the `EVOLVE-BLOCK` that defines ordered tactic composition. Each candidate is evaluated on SMT-LIB benchmark instances with fixed per-instance timeout constraints, and scored by solve rate and robustness.

The core approach is to keep a minimal baseline (`primary_tactics = ["smt"]`) and let the LLM discover stronger sequential tactic pipelines (Then composition) from a curated list of tactic building blocks. Evolution runs in generations, keeps an archive of useful programs, and exploits evaluation feedback to refine strategy quality.

The execution model enforces strict wall-clock limits per instance via subprocess timeout guards, while still allowing rich in-process tactic composition for actual solving. This keeps runs safe and bounded, while preserving flexibility for evolved strategy behavior.

## Baseline

- Baseline strategy starts with `primary_tactics = ["smt"]`
- Evolved programs modify tactic order/composition inside the `EVOLVE-BLOCK`
- Solver applies the evolved tactic pipeline before final solve checks

## Startup

### 1) Install

```bash
uv venv --python 3.11
.venv\Scripts\activate
uv pip install -e .
```

### 2) Run Z3 evolution

```bash
python examples/z3_strategy/run_evo.py
```

### 3) Inspect outputs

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

- [ ] Improve LLM mutation reliability pipeline.
  - Reduce out-of-editable-region patch attempts.
  - Reduce `No changes applied` responses by strengthening patch anchors/format rules.
  - Add handling/retry path for `LLM response content was None` with useful diagnostics.

- [ ] Evaluate stronger LLM models than `openrouter/free` for mutation quality.
  - Shortlist candidate models for diff-style code editing reliability.
  - Run small A/B smoke tests on patch validity + score movement.
  - Choose a default model set and temperatures for stable evolution runs.

- [ ] Make evolution substantially more exploratory and strategy-aware (avoid tiny list edits only).
  - Increase mutation diversity so candidates are structurally different, not just `+ simplify` style increments.
  - Add family-aware strategy search (e.g., QF_NRA-focused pipelines with nonlinear/arithmetic tactics).
  - Extend strategy representation beyond only `primary_tactics` list (e.g., staged pipelines, conditional variants, tactic parameters).
  - Add novelty pressure and anti-duplicate checks so near-identical tactic lists are rejected.
