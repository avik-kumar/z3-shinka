"""Z3 Strategy Synthesis Evaluator (Stage 1a virtual-union / ParOr verify).

Default path uses run_experiment virtual-union fitness (evolution).
Pass --deploy-par-or to re-score with true z3.ParOr + fail-if-undecided.
combined_score is solve rate. par10_avg is recorded and is not the objective.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from shinka.core import run_shinka_eval
from run_config import BENCHMARK_DIR, TEST_DIR, INSTANCE_TIMEOUT_MS
from result_schema import sha256_benchmark_dir, write_shared_result

TIMEOUT_MS = INSTANCE_TIMEOUT_MS
_INSTANCES: list[str] = []
_BENCHMARK_DIR = BENCHMARK_DIR
_EVAL_MODE = "virtual_union"


def get_smt_instances(benchmark_dir=BENCHMARK_DIR):
    """Return every .smt2 path under benchmark_dir, sorted. No instance cap."""
    instances = []
    path = Path(benchmark_dir)

    if not path.exists():
        raise FileNotFoundError(f"Benchmark directory not found: {benchmark_dir}")

    for smt_file in path.rglob("*.smt2"):
        instances.append(str(smt_file.resolve()))

    instances = sorted(instances)
    if not instances:
        raise ValueError(f"No .smt2 files found in {benchmark_dir}")
    return instances


def get_kwargs(run_idx: int) -> dict:
    """Kwargs for one run_experiment call. Uses the list chosen in main."""
    return {
        "instance_path": _INSTANCES[run_idx],
        "timeout_ms": TIMEOUT_MS,
        "eval_mode": _EVAL_MODE,
    }


def aggregate_metrics(results: list) -> dict:
    """
    Aggregate results from multiple runs into summary metrics.

    Args:
        results (list): List of stats dicts from solve_instance calls

    Returns:
        dict: Aggregated metrics with combined_score, public, private, extra_data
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

    per_instance_results = []

    for stats in results:
        win_idx = stats.get("winning_arm_index")
        per_instance_results.append(
            {
                "instance": stats.get("instance"),
                "result": stats.get("result"),
                "solve_time": stats.get("solve_time", 0.0),
                "error": stats.get("error"),
                "eval_mode": stats.get("eval_mode"),
                "winning_arm_index": win_idx,
                "arm_results": stats.get("arm_results"),
            }
        )

        if stats.get("solved", False):
            solved_count += 1
            solve_times.append(stats.get("solve_time", 0.0))
            if win_idx is not None:
                winning_arm_counts[int(win_idx)] += 1
            for i, arm_out in enumerate(stats.get("arm_results") or []):
                if arm_out.get("solved"):
                    arm_solve_counts[i] += 1

            if stats["result"] == "sat":
                sat_count += 1
            elif stats["result"] == "unsat":
                unsat_count += 1
        else:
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

    unsolved_ids = []
    for stats in results:
        if not stats.get("solved", False):
            inst = stats.get("instance") or ""
            unsolved_ids.append(Path(inst).stem)

    solver_evaluation_count = sum(
        len(stats.get("arm_results") or []) for stats in results
    )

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
            "unsolved_instance_ids": unsolved_ids,
            "per_arm_unique_solve_counts": dict(sorted(arm_solve_counts.items())),
            "winning_arm_histogram": dict(sorted(winning_arm_counts.items())),
        },
        "solver_evaluation_count": solver_evaluation_count,
        "extra_data": {
            "benchmark_dir": _BENCHMARK_DIR,
            "timeout_ms": TIMEOUT_MS,
            "eval_mode": _EVAL_MODE,
        },
    }


def validate_fn(stats: dict) -> tuple:
    """
    Validate that a single result is properly formatted.

    Args:
        stats (dict): Stats dictionary from solve_instance

    Returns:
        tuple: (is_valid: bool, error_message: Optional[str])
    """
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


def main(
    program_path: str,
    results_dir: str,
    max_instances: int = None,
    benchmark_dir: str = None,
    split: str = "train",
    deploy_par_or: bool = False,
):
    """
    Main evaluator entry point.

    Args:
        program_path (str): Path to the evolved program (initial.py)
        results_dir (str): Directory to save evaluation results
        max_instances (int): Max number of instances to test (None = all)
        benchmark_dir (str): Directory of .smt2 files (default: train dir)
        deploy_par_or (bool): If True, score with true z3.ParOr (not virtual union)
    """
    global _INSTANCES, _BENCHMARK_DIR, _EVAL_MODE
    if benchmark_dir:
        directory = benchmark_dir
    elif split == "test":
        directory = TEST_DIR
    else:
        directory = BENCHMARK_DIR
    _BENCHMARK_DIR = str(directory)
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

    bench_path = Path(directory)
    dataset_hash = sha256_benchmark_dir(bench_path) if bench_path.is_dir() else ""
    shared_path = write_shared_result(
        results_dir,
        split=split,
        dataset_hash=dataset_hash,
        metrics=metrics,
        program_path=program_path,
        extra={"eval_mode": _EVAL_MODE},
    )
    print(f"Wrote {shared_path}")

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
        help="Dir to save results (metrics.json, correct.json)",
    )
    parser.add_argument(
        "--split",
        choices=("train", "test"),
        default="train",
        help="Dataset split (default: train). Overrides --benchmark-dir when set.",
    )
    parser.add_argument(
        "--benchmark-dir",
        dest="benchmark_dir",
        type=str,
        default=None,
        help="Directory of .smt2 files (default: train or test dir from run_config)",
    )
    parser.add_argument(
        "--max_instances",
        type=int,
        default=None,
        help="Max number of instances to test (default: all files in the directory)",
    )
    parser.add_argument(
        "--deploy-par-or",
        action="store_true",
        help=(
            "Re-score with true z3.ParOr + fail-if-undecided (shared 10s wall). "
            "Writes under results_dir/deploy_par_or by default. Not used in evolution."
        ),
    )
    parsed_args = parser.parse_args()
    metrics, correct, err = main(
        parsed_args.program_path,
        parsed_args.results_dir,
        max_instances=parsed_args.max_instances,
        benchmark_dir=parsed_args.benchmark_dir,
        split=parsed_args.split,
        deploy_par_or=parsed_args.deploy_par_or,
    )

    if correct:
        print("Evaluation completed successfully.")
    else:
        print(f"Evaluation failed: {err}")

    print(f"eval_mode={_EVAL_MODE}")
    print("Metrics:")
    for key, value in metrics.items():
        if isinstance(value, str) and len(value) > 100:
            print(f"  {key}: <string_too_long_to_display>")
        elif isinstance(value, dict):
            print(f"  {key}: {json.dumps(value) if key == 'public' else '<dict>'}")
        else:
            print(f"  {key}: {value}")
