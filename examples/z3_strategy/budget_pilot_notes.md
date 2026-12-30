# Dev budget pilot (plain UCT on a train slice)

Procedure to choose a **provisional search budget `B`** (solver evaluations on **train only**) before paper-scale tuning on FastSMT. This doc is Phase 6 of the qfnia_dev pre–Stage 1b plan; it does **not** freeze paper `B`.

## What `B` means here

| Term | Definition |
|------|------------|
| **Solver evaluation** | One Z3 execution of one **arm** (tactic chain) on one **train** instance. Virtual-union recomposition of cached arms does **not** count. Matches `solver_evaluation_count` / `budget_solver_evals` in `shared_result` once Phase 3 wiring lands. |
| **`B`** | Total solver evaluations allowed for **search** on the **train** split (UCT, PUCT, Shinka portfolio evals that miss the arm cache). Holdout **test** scoring is out of band and does not consume `B`. |
| **Plain UCT** | z3alpha MCTS **without** LLM prior (`prior_context=false`, no `--llm-prior`). PUCT uses the same curve shape but is not used to set `B` (prior changes sample efficiency, not the accounting unit). |

Paper `B` will be set later on the full FastSMT train set. Dev `B` should be large enough that UCT and Shinka 1a are not starved, small enough that pilot runs finish on a cloud VM in reasonable wall time.

## Prerequisites

Complete (or stub-smoke) the earlier plan phases:

1. **`data/qfnia_dev`** installed — train at `data/qfnia_dev/train/benchmarks/` (89 instances), manifest + `split_summary.json` with `train_hash`.
2. **z3alpha sibling** on branch `llm`, `Z3ALPHA_ROOT` set; launchers under `scripts/run_z3alpha_uct.sh` and experiment template `examples/z3_strategy/z3alpha/experiments/qfnia_dev_uct.json`.
3. **`z3alpha_export.py`** produces `shared_result.json` with `method=uct_mcts`, `split=train`, and monotonic eval accounting.
4. **Per-arm timeout** aligned with dev semantics (plan target: **10s per arm**, portfolio / virtual-union mode consistent with Shinka).

Until those exist, treat steps below as the contract the pilot must satisfy; dry-run on `tests/smt-tests` only checks tooling, not `B`.

## Pilot train slice (~30 instances)

Use a **fixed, documented** subset of train so curves are reproducible across machines and reruns.

**Recommended selection**

1. Read `data/qfnia_dev/manifest.csv`; keep rows with `split=train`.
2. Sort by `instance_id` (basename) ascending.
3. Take the first **30** rows (if train has fewer than 30, use all train and note `n_train` in the pilot artifact).

**Optional stricter reproducibility**

- Write the list once:

```bash
python - <<'PY'
import csv
from pathlib import Path

root = Path("data/qfnia_dev")
rows = sorted(
    (r for r in csv.DictReader((root / "manifest.csv").open()) if r["split"] == "train"),
    key=lambda r: r["instance_id"],
)[:30]
out = root / "train" / "pilot_slice_30.txt"
out.parent.mkdir(parents=True, exist_ok=True)
paths = [str((root / "train" / "benchmarks" / r["instance_id"]).resolve()) for r in rows]
out.write_text("\n".join(paths) + "\n")
print(f"wrote {out} ({len(paths)} instances)")
PY
```

- Point z3alpha / export at `pilot_slice_30.txt` (exact CLI flag depends on upstream; symlinking into a temp dir of 30 `.smt2` files is an acceptable fallback).

Record in the pilot log: `train_hash`, slice file path, and `n_pilot=30`.

## Run plain UCT (dev scale)

**Goal:** obtain pairs `(cumulative_solver_evals, pilot_instances_solved)` as search progresses.

### A. Single long run + log scrape (preferred if z3alpha logs each expansion)

```bash
export Z3ALPHA_ROOT="${Z3ALPHA_ROOT:-/agent/repos/z3alpha}"
export QFNIA_TRAIN="${QFNIA_TRAIN:-$(pwd)/data/qfnia_dev/train/benchmarks}"
# Optional: pilot-only dir or file list — see slice section above.

bash scripts/run_z3alpha_uct.sh \
  examples/z3_strategy/z3alpha/experiments/qfnia_dev_uct.json \
  --train-dir "$QFNIA_TRAIN" \
  --max-instances 30 \
  --no-llm-prior
```

After the run:

```bash
python examples/z3_strategy/z3alpha_export.py \
  --z3alpha-run-dir "$RUN_DIR" \
  --split train \
  --output budget_pilot/uct_run/shared_result.json
```

Inspect z3alpha stdout/JSONL for per-step eval totals. If the exporter does not yet emit a time series, add a **checkpoint field** to the export (preferred) or append eval/solved pairs to `budget_pilot/uct_run/curve.csv` manually from logs.

### B. Sweeps over `--max-solver-evals` (when only final counters exist)

If the search loop only reports totals at shutdown, run a **grid** of budgets on the **same** slice and seed:

| Step | `--max-solver-evals` | Notes |
|------|----------------------|--------|
| 1 | 200 | Smoke |
| 2 | 500 | |
| 3 | 1_000 | |
| 4 | 2_000 | |
| 5 | 5_000 | |
| 6 | 10_000 | Stop early if wall time explodes |

Use identical z3alpha config except for the eval cap. For each run, export `shared_result.json` and record:

- `solver_evaluation_count` (or `budget_solver_evals`)
- `pilot_instances_solved` — count of pilot slice instances solved by the **best portfolio at termination** (from export metrics, not train-wide if the run used a wider dir).

**Fairness:** cold arm cache per grid point **or** document that later points reuse cache (only the latter reflects production). For `B` estimation, **cold cache per point** is safer (monotonic evals); production search uses one cache across the run.

### C. Smoke checklist

- [ ] `split=train` only; no test paths in config.
- [ ] `prior_context=false` / plain UCT.
- [ ] Eval counter increases when new arms hit Z3 on train instances.
- [ ] At least three points on the curve (not just start/end).

## Metric: solved vs evals

**Y-axis (solved):** number of instances in the **pilot slice** that the current best strategy/portfolio solves within the per-arm timeout policy.

**X-axis (evals):** cumulative **solver evaluations** on train (cache misses), not wall clock.

**Optional secondary plots** (for debugging only, not for choosing `B`):

- Wall time vs evals (detect Z3 hangs / subprocess slack issues).
- Unique arms vs evals (detect duplicate chain re-evaluation if cache is broken).

Store the series as CSV:

```text
solver_evals,pilot_solved,run_id,notes
200,4,uct_grid_200,cold_cache
500,9,uct_grid_500,cold_cache
...
```

## Plot

Minimal matplotlib (run from repo root after CSV exists):

```bash
python - <<'PY'
import csv
from pathlib import Path

import matplotlib.pyplot as plt

rows = list(csv.DictReader(Path("budget_pilot/curve.csv").open()))
xs = [int(r["solver_evals"]) for r in rows]
ys = [int(r["pilot_solved"]) for r in rows]

plt.figure(figsize=(6, 4))
plt.plot(xs, ys, marker="o")
plt.xlabel("Cumulative solver evaluations (train)")
plt.ylabel(f"Pilot instances solved (n={len(rows) and '30'})")
plt.title("Plain UCT — dev budget pilot")
plt.grid(True, alpha=0.3)
Path("budget_pilot").mkdir(exist_ok=True)
plt.savefig("budget_pilot/solved_vs_evals.png", dpi=150, bbox_inches="tight")
print("wrote budget_pilot/solved_vs_evals.png")
PY
```

Commit the PNG only in experiment branches if useful; default is to keep artifacts under `budget_pilot/` (gitignored) and attach PNG to the PR or lab notebook.

## Propose provisional `B` for dev

Apply all of the following; record rationale in `budget_pilot/decision.md` (freeform, local).

1. **Feasibility ceiling:** Let `E_max` be the largest eval cap you can afford on **full train (89)** for one UCT and one Shinka smoke within your VM quota. Provisional `B_dev ≤ E_max`.

2. **Knee on the pilot curve:** On the pilot slice, let `S_max` be solved at the highest eval point. Choose the **smallest** `evals_k` such that `solved(evals_k) ≥ 0.9 · S_max`. Set `B_knee = evals_k × (89 / n_pilot)` (scale instance coverage; round up to a nice step, e.g. nearest 500).

3. **Marginal gain:** If the last grid step adds fewer than **2** additional solved instances on the pilot slice, do not extrapolate much higher; cap `B` at that step’s scaled evals.

4. **Cross-method parity:** Once Shinka 1a reports `budget_solver_evals` on the same slice, `B_dev` should allow **at least** as many evaluations as UCT needs to reach the same `pilot_solved` (otherwise comparisons favor the more sample-efficient method arbitrarily).

**Report**

```text
B_dev_provisional = <integer>
pilot: n=30, S_max=<>, evals at 90% S_max=<>
scaled_to_89=<>
E_max=<>
rationale: <one paragraph>
```

**Not in scope:** choosing paper `B`, PUCT prior strength, or test-set reporting. After Stage 1b, rerun the pilot on **full train** before locking `B` for leaderboard runs.

## Relationship to Shinka evolution budget

Shinka generations consume train evals via portfolio evaluation (cache misses). When wiring `budget.py` / `--max-solver-evals`:

- Use the same `B_dev_provisional` as z3alpha UCT for apples-to-apples dev experiments.
- Evolution **fitness** stays train-only; test remains a separate `evaluate.py --split test` command (see plan Phase 1).

## Files and artifacts

| Path | Purpose |
|------|---------|
| `data/qfnia_dev/train/pilot_slice_30.txt` | Optional frozen slice list |
| `budget_pilot/curve.csv` | Data for plot |
| `budget_pilot/solved_vs_evals.png` | Figure |
| `budget_pilot/decision.md` | Human-readable `B_dev` choice |
| `budget_pilot/uct_run/shared_result.json` | Exported eval metrics per run |

Add `budget_pilot/` to `.gitignore` when that directory is used for local outputs (optional hygiene PR).

## Tiny script hook (optional)

If log scraping becomes repetitive, add `examples/z3_strategy/budget_pilot_collect.py` that:

1. Reads one or more exported `shared_result.json` files or z3alpha JSONL checkpoints.
2. Writes `budget_pilot/curve.csv`.

Keep it out of this milestone unless a pilot run is blocked without it; the inline snippets above are sufficient for the first pass.