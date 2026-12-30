"""Z3 Strategy Synthesis Evaluator (Stage 1a virtual-union + arm cache).

Default path scores portfolios via per-arm cache and compose_virtual_union.
Pass --no-arm-cache to use whole-instance subprocess scoring.
Pass --deploy-par-or for true z3.ParOr verification (no arm cache).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

from shinka.core import run_shinka_eval
from shinka.core.wrap_eval import load_program, save_json_results

from arm_cache import ArmCache, compose_virtual_union, normalize_tactic_chain
from budget import BudgetCounter
from initial import solve_single_arm
from result_schema import sha256_benchmark_dir, write_shared_result
from run_config import (
    ARM_CACHE_DIR,
    BENCHMARK_DIR,
    INSTANCE_TIMEOUT_MS,
    LOGIC,
    TEST_BENCHMARK_DIR,
    TRAIN_BENCHMARK_DIR,
    dataset_hash_for_split,
)

TIMEOUT_MS = INSTANCE_TIMEOUT_MS
_INSTANCES: list[str] = []
_BENCHMARK_DIR = BENCHMARK_DIR
_EVAL_MODE = "virtual_union"
_SPLIT = "train"


def get_smt_instances(benchmark_dir: str = BENCHMARK_DIR) -> list[str]:
    """Return every .smt2 path under benchmark_dir, sorted."""
    instances: list[str] = []
    path = Path(benchmark_dir)

    if not path.exists():
        raise FileNotFoundError(f"Benchmark directory not found: {benchmark_dir}")

    for smt_file in path.rglob("*.smt2"):
        instances.append(str(smt_file.resolve()))

    instances = sorted(instances)
    if not instances:
        raise ValueError(f"No .smt2 files found in {benchmark_dir}")
    return instances


def _instance_basename(instance_path: str | None) -> str:
    if not instance_path:
        return ""
    return Path(instance_path).name


def get_kwargs(run_idx: int) -> dict:
    """Kwargs for one run_experiment call (legacy subprocess path)."""
    return {
        "instance_path": _INSTANCES[run_idx],
        "timeout_ms": TIMEOUT_MS,
        "eval_mode": _EVAL_MODE,
    }


def aggregate_metrics(results: list) -> dict:
    """Aggregate per-instance stats into Shinka metrics.

    Stage 1b will map ``private`` → ``metrics["text_feedback"]`` when
    ``use_text_feedback=True``.
    """
    solved_count = 0
    total_count = len(results)
    solve_times = []
    sat_count = 0
    unsat_count = 0
    unknown_count = 0
    error_count = 0
    timeouts = 0
    winning_arm_counts: Counter = Counter()
    arm_solve_counts: Counter = Counter()
    unsolved_instance_ids: list[str] = []

    per_instance_results = []

    for stats in results:
        win_idx = stats.get("winning_arm_index")
        arm_results = stats.get("arm_results") or []
        instance_id = _instance_basename(stats.get("instance"))
        per_instance_results.append(
            {
                "instance": stats.get("instance"),
                "instance_id": instance_id,
                "result": stats.get("result"),
                "solve_time": stats.get("solve_time", 0.0),
                "error": stats.get("error"),
                "eval_mode": stats.get("eval_mode"),
                "winning_arm_index": win_idx,
                "arm_results": arm_results,
            }
        )

        if stats.get("solved", False):
            solved_count += 1
            solve_times.append(stats.get("solve_time", 0.0))
            if win_idx is not None:
                winning_arm_counts[int(win_idx)] += 1
            for i, arm_out in enumerate(arm_results):
                if arm_out.get("solved"):
                    arm_solve_counts[i] += 1

            if stats["result"] == "sat":
                sat_count += 1
            elif stats["result"] == "unsat":
                unsat_count += 1
        else:
            if instance_id:
                unsolved_instance_ids.append(instance_id)
            if stats["result"] == "unknown":
                unknown_count += 1
                timeouts += 1
            elif stats["result"] == "error":
                error_count += 1

    timeout_s = TIMEOUT_MS / 1000.0
    par10 = 0.0
    for stats in results:
        if stats.get("solved", False):
            par10 += float(stats.get("solve_time", 0.0) or 0.0)
        else:
            par10 += 10.0 * timeout_s
    par10_avg = par10 / total_count if total_count > 0 else 0.0

    solve_rate = solved_count / total_count if total_count > 0 else 0.0
    avg_solve_time = sum(solve_times) / len(solve_times) if solve_times else 0.0

    return {
        "combined_score": solve_rate,
        "public": {
            "solve_rate": solve_rate,
            "solved_count": solved_count,
            "total_count": total_count,
            "sat_count": sat_count,
            "unsat_count": unsat_count,
            "unknown_count": unknown_count,
            "error_count": error_count,
            "timeouts": timeouts,
            "avg_solve_time": avg_solve_time,
            "par10_avg": par10_avg,
            "eval_mode": _EVAL_MODE,
            "winning_arm_counts": dict(sorted(winning_arm_counts.items())),
            "arm_solve_counts": dict(sorted(arm_solve_counts.items())),
        },
        "private": {
            "per_instance_results": per_instance_results,
            "unsolved_instance_ids": sorted(unsolved_instance_ids),
            "per_arm_unique_solve_counts": dict(sorted(arm_solve_counts.items())),
            "winning_arm_histogram": dict(sorted(winning_arm_counts.items())),
        },
        "extra_data": {
            "benchmark_dir": _BENCHMARK_DIR,
            "timeout_ms": TIMEOUT_MS,
            "eval_mode": _EVAL_MODE,
            "split": _SPLIT,
        },
    }


def validate_fn(stats: dict) -> tuple:
    """Validate one instance result."""
    required_keys = ["instance", "result", "solve_time", "solved"]
    if not all(key in stats for key in required_keys):
        return False, f"Missing required keys. Has: {set(stats.keys())}"

    if not isinstance(stats["solved"], bool):
        return False, f"'solved' must be bool, got {type(stats['solved'])}"

    if not isinstance(stats["solve_time"], (int, float)):
        return False, f"'solve_time' must be numeric, got {type(stats['solve_time'])}"

    if stats["result"] not in ["sat", "unsat", "unknown", "error"]:
        return False, f"Invalid result: {stats['result']}"

    return True, None


def _load_portfolio_arms(program_path: str) -> list[list[str]]:
    module = load_program(program_path)
    get_strategy = getattr(module, "get_strategy", None)
    validate_arms = getattr(module, "_validate_arms", None)
    if get_strategy is None or validate_arms is None:
        raise ValueError(
            f"{program_path} must define get_strategy() and _validate_arms() "
            "for arm-cache evaluation"
        )
    return validate_arms(get_strategy())


def _run_with_arm_cache(
    program_path: str,
    instances: list[str],
    *,
    budget: BudgetCounter | None,
    clear_cache: bool,
) -> tuple[list[dict], ArmCache, bool]:
    dataset_hash = sha256_benchmark_dir(_BENCHMARK_DIR)
    cache = ArmCache(dataset_hash=dataset_hash, timeout_ms=TIMEOUT_MS, cache_dir=ARM_CACHE_DIR)

    if clear_cache:
        logic_root = Path(ARM_CACHE_DIR) / LOGIC / dataset_hash
        if logic_root.exists():
            import shutil

            shutil.rmtree(logic_root)

    arms = _load_portfolio_arms(program_path)

    def eval_fn(chain: list[str], instance_path: str) -> dict:
        normalize_tactic_chain(chain)
        return solve_single_arm(
            instance_path,
            chain,
            TIMEOUT_MS,
            program_path=program_path,
        )

    results = compose_virtual_union(arms, instances, cache, eval_fn, budget=budget)
    budget_exhausted = len(results) < len(instances)
    if budget_exhausted:
        print(
            f"Stopped early: completed {len(results)}/{len(instances)} instances "
            "before --max-solver-evals",
            file=sys.stderr,
        )

    for stats in results:
        ok, msg = validate_fn(stats)
        if not ok:
            raise ValueError(msg)

    return results, cache, budget_exhausted


def main(
    program_path: str,
    results_dir: str,
    max_instances: int | None = None,
    benchmark_dir: str | None = None,
    deploy_par_or: bool = False,
    use_arm_cache: bool = True,
    split: str = "train",
    max_solver_evals: int | None = None,
    clear_arm_cache: bool = False,
) -> tuple[dict, bool, str | None]:
    """Evaluate program_path on benchmark_dir; write metrics + shared_result."""
    global _INSTANCES, _BENCHMARK_DIR, _EVAL_MODE, _SPLIT

    directory = benchmark_dir
    if directory is None:
        directory = TEST_BENCHMARK_DIR if split == "test" else BENCHMARK_DIR
    _BENCHMARK_DIR = str(directory)
    _SPLIT = split
    _EVAL_MODE = "par_or" if deploy_par_or else "virtual_union"

    if deploy_par_or:
        results_path = Path(results_dir)
        if results_path.name != "deploy_par_or" and not str(results_path).endswith(
            "deploy_par_or"
        ):
            results_dir = str(results_path / "deploy_par_or")
        Path(results_dir).mkdir(parents=True, exist_ok=True)

    instances = get_smt_instances(directory)
    if max_instances is not None:
        instances = instances[:max_instances]
    _INSTANCES = instances

    cache_hits = 0
    cache_misses = 0
    budget_exhausted = False
    budget = BudgetCounter(max_solver_evals) if max_solver_evals is not None else None

    if use_arm_cache and not deploy_par_or:
        raw_results, cache, budget_exhausted = _run_with_arm_cache(
            program_path,
            instances,
            budget=budget,
            clear_cache=clear_arm_cache,
        )
        cache_hits = cache.hits
        cache_misses = cache.misses
        metrics = aggregate_metrics(raw_results)
        err_messages: list[str] = []
        for stats in raw_results:
            ok, msg = validate_fn(stats)
            if not ok and msg:
                err_messages.append(msg)
        correct = len(err_messages) == 0 and len(raw_results) == len(instances)
        err = "; ".join(err_messages) if err_messages else None
        if budget_exhausted:
            correct = False
            err = err or "solver eval budget exhausted before all instances"
        save_json_results(results_dir, metrics, correct, err)
    else:
        num_runs = len(instances)
        metrics, correct, err = run_shinka_eval(
            program_path=program_path,
            results_dir=results_dir,
            experiment_fn_name="run_experiment",
            num_runs=num_runs,
            get_experiment_kwargs=get_kwargs,
            aggregate_metrics_fn=aggregate_metrics,
            validate_fn=validate_fn,
        )
        cache_hits = 0
        cache_misses = metrics.get("public", {}).get("total_count", len(instances))

    solver_evaluation_count = cache_misses
    try:
        dataset_hash = dataset_hash_for_split(split)
    except (FileNotFoundError, ValueError):
        dataset_hash = sha256_benchmark_dir(_BENCHMARK_DIR)
    shared_path = write_shared_result(
        results_dir,
        split=split,
        dataset_hash=dataset_hash,
        metrics=metrics,
        cache_hits=cache_hits,
        cache_misses=cache_misses,
        solver_evaluation_count=solver_evaluation_count,
        logic=LOGIC,
        benchmark_dir=_BENCHMARK_DIR,
        timeout_ms=TIMEOUT_MS,
        eval_mode=_EVAL_MODE,
        extra={
            "max_solver_evals": max_solver_evals,
            "arm_cache": use_arm_cache and not deploy_par_or,
        },
    )
    print(f"Wrote {shared_path}")

    metrics.setdefault("public", {})["cache_hits"] = cache_hits
    metrics["public"]["cache_misses"] = cache_misses
    metrics["public"]["solver_evaluation_count"] = solver_evaluation_count

    return metrics, correct, err


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Z3 strategy evaluator (Stage 1a)")
    parser.add_argument(
        "--program_path",
        type=str,
        default="examples/z3_strategy/initial.py",
        help="Path to program to evaluate (must contain 'run_experiment')",
    )
    parser.add_argument(
        "--results_dir",
        type=str,
        default="results",
        help="Dir to save results (metrics.json, correct.json, shared_result.json)",
    )
    parser.add_argument(
        "--benchmark-dir",
        dest="benchmark_dir",
        type=str,
        default=None,
        help="Directory of .smt2 files (default: train or test dir from --split)",
    )
    parser.add_argument(
        "--split",
        type=str,
        default="train",
        choices=["train", "test"],
        help="Dataset split (selects benchmark dir when --benchmark-dir omitted)",
    )
    parser.add_argument(
        "--max_instances",
        type=int,
        default=None,
        help="Max number of instances to test (default: all files in the directory)",
    )
    parser.add_argument(
        "--max-solver-evals",
        dest="max_solver_evals",
        type=int,
        default=None,
        help="Hard cap on cache-miss arm evaluations (dev smoke budget)",
    )
    parser.add_argument(
        "--clear-arm-cache",
        action="store_true",
        help="Delete on-disk cache entries for this dataset hash before eval",
    )
    parser.add_argument(
        "--no-arm-cache",
        action="store_true",
        help="Disable arm cache (whole-instance subprocess per benchmark)",
    )
    parser.add_argument(
        "--deploy-par-or",
        action="store_true",
        help=(
            "Re-score with true z3.ParOr + fail-if-undecided (shared wall). "
            "Not used in evolution; arm cache disabled."
        ),
    )
    parsed_args = parser.parse_args()
    metrics, correct, err = main(
        parsed_args.program_path,
        parsed_args.results_dir,
        max_instances=parsed_args.max_instances,
        benchmark_dir=parsed_args.benchmark_dir,
        deploy_par_or=parsed_args.deploy_par_or,
        use_arm_cache=not parsed_args.no_arm_cache,
        split=parsed_args.split,
        max_solver_evals=parsed_args.max_solver_evals,
        clear_arm_cache=parsed_args.clear_arm_cache,
    )

    if correct:
        print("Evaluation completed successfully.")
    else:
        print(f"Evaluation failed: {err}")

    print(f"eval_mode={_EVAL_MODE} split={_SPLIT}")
    print("Metrics:")
    for key, value in metrics.items():
        if isinstance(value, str) and len(value) > 100:
            print(f"  {key}: <string_too_long_to_display>")
        elif isinstance(value, dict):
            print(f"  {key}: {json.dumps(value) if key == 'public' else '<dict>'}")
        else:
            print(f"  {key}: {value}")