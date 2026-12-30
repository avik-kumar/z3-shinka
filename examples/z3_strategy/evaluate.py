"""Z3 Strategy Synthesis Evaluator

Evaluates evolved Z3 strategies on a dataset of SMT-LIB instances.
Computes metrics: solve-rate (primary), timing (secondary tiebreaker).

Shared result convention (train vs test):
  - Always writes ``shared_result.json`` with top-level ``split`` (``train`` | ``test``),
    ``logic``, ``dataset_hash``, and aggregated metrics.
  - When ``split=test``, also writes ``shared_result_test.json`` (same payload) for holdout tooling.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from shinka.core import run_shinka_eval
from run_config import (
    INSTANCE_TIMEOUT_MS,
    LOGIC,
    MAX_SMT_INSTANCES,
    TRAIN_BENCHMARK_DIR,
    TEST_BENCHMARK_DIR,
    benchmark_dir_for_split,
    dataset_hash_for_split,
)

TIMEOUT_MS = INSTANCE_TIMEOUT_MS

# Set during main() for aggregate_metrics / shared_result export.
_EVAL_CTX: dict[str, Any] = {
    "split": "train",
    "benchmark_dir": TRAIN_BENCHMARK_DIR,
    "dataset_hash": "",
}


def get_smt_instances(benchmark_dir: str | Path | None = None) -> list[str]:
    """Return absolute paths to .smt2 files under the benchmark directory."""
    path = Path(benchmark_dir if benchmark_dir is not None else _EVAL_CTX["benchmark_dir"])
    if not path.exists():
        raise FileNotFoundError(
            f"Benchmark directory not found: {path}. "
            "Run examples/z3_strategy/install_qfnia_dev.py (Phase 0) or pass --benchmark-dir."
        )
    instances = sorted(str(p.resolve()) for p in path.rglob("*.smt2"))
    max_instances = os.environ.get("MAX_SMT_INSTANCES")
    if max_instances:
        instances = instances[: int(max_instances)]
    if not instances:
        raise ValueError(f"No .smt2 files found in {path}")
    return instances


def get_kwargs(run_idx: int) -> dict:
    instances = get_smt_instances()
    instance_path = instances[run_idx % len(instances)]
    return {
        "instance_path": instance_path,
        "timeout_ms": TIMEOUT_MS,
    }


def aggregate_metrics(results: list) -> dict:
    solved_count = 0
    total_count = len(results)
    solve_times = []
    sat_count = 0
    unsat_count = 0
    unknown_count = 0
    error_count = 0
    timeouts = 0
    per_instance_results = []

    for stats in results:
        per_instance_results.append(
            {
                "instance": stats.get("instance"),
                "result": stats.get("result"),
                "solve_time": stats.get("solve_time", 0.0),
                "error": stats.get("error"),
            }
        )
        if stats.get("solved", False):
            solved_count += 1
            solve_times.append(stats.get("solve_time", 0.0))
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

    solve_rate = solved_count / total_count if total_count > 0 else 0.0
    avg_solve_time = sum(solve_times) / len(solve_times) if solve_times else 0.0
    benchmark_dir = _EVAL_CTX["benchmark_dir"]
    split = _EVAL_CTX["split"]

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
        },
        "private": {
            "per_instance_results": per_instance_results,
        },
        "extra_data": {
            "split": split,
            "logic": LOGIC,
            "dataset_hash": _EVAL_CTX["dataset_hash"],
            "benchmark_dir": str(benchmark_dir),
            "timeout_ms": TIMEOUT_MS,
        },
    }


def validate_fn(stats: dict) -> tuple:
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


def build_shared_result(metrics: dict, *, split: str, dataset_hash: str, benchmark_dir: Path) -> dict:
    """Top-level shared_result schema for Shinka / z3alpha comparison (extended in later phases)."""
    return {
        "split": split,
        "logic": LOGIC,
        "dataset_hash": dataset_hash,
        "benchmark_dir": str(benchmark_dir),
        "timeout_ms": TIMEOUT_MS,
        "combined_score": metrics.get("combined_score"),
        "public": metrics.get("public", {}),
        "private": metrics.get("private", {}),
    }


def write_shared_result(results_dir: str | Path, payload: dict, *, split: str) -> None:
    results_path = Path(results_dir)
    results_path.mkdir(parents=True, exist_ok=True)
    shared_path = results_path / "shared_result.json"
    with shared_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    print(f"Shared result saved to {shared_path}")
    if split == "test":
        test_path = results_path / "shared_result_test.json"
        with test_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        print(f"Holdout copy saved to {test_path}")


def main(
    program_path: str,
    results_dir: str,
    max_instances: int | None = None,
    *,
    split: str = "train",
    benchmark_dir: str | Path | None = None,
):
    bench_path = Path(benchmark_dir) if benchmark_dir else benchmark_dir_for_split(split)
    dataset_hash = dataset_hash_for_split(split)
    _EVAL_CTX["split"] = split
    _EVAL_CTX["benchmark_dir"] = bench_path
    _EVAL_CTX["dataset_hash"] = dataset_hash

    instances = get_smt_instances(bench_path)
    if max_instances:
        instances = instances[:max_instances]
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

    shared = build_shared_result(
        metrics, split=split, dataset_hash=dataset_hash, benchmark_dir=bench_path
    )
    write_shared_result(results_dir, shared, split=split)
    return metrics, correct, err


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Z3 strategy evaluator")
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
        "--split",
        choices=("train", "test"),
        default="train",
        help="Dataset split under data/qfnia_dev (default: train for evolution fitness)",
    )
    parser.add_argument(
        "--benchmark-dir",
        type=str,
        default=None,
        help="Override benchmark directory (otherwise train/ or test/ from --split)",
    )
    parser.add_argument(
        "--max_instances",
        type=int,
        default=None,
        help=f"Max instances to evaluate (default: all; env MAX_SMT_INSTANCES caps at {MAX_SMT_INSTANCES} when set by run_evo)",
    )
    parsed_args = parser.parse_args()

    # Legacy default when only MAX_SMT_INSTANCES env is set and CLI omitted.
    max_inst = parsed_args.max_instances
    if max_inst is None and os.environ.get("MAX_SMT_INSTANCES"):
        try:
            max_inst = int(os.environ["MAX_SMT_INSTANCES"])
        except ValueError:
            max_inst = MAX_SMT_INSTANCES

    metrics, correct, err = main(
        parsed_args.program_path,
        parsed_args.results_dir,
        max_instances=max_inst,
        split=parsed_args.split,
        benchmark_dir=parsed_args.benchmark_dir,
    )

    if correct:
        print("Evaluation completed successfully.")
    else:
        print(f"Evaluation failed: {err}")

    print("Metrics:")
    for key, value in metrics.items():
        if isinstance(value, str) and len(value) > 100:
            print(f"  {key}: <string_too_long_to_display>")
        elif isinstance(value, dict):
            print(f"  {key}: <dict>")
        else:
            print(f"  {key}: {value}")