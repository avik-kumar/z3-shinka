#!/usr/bin/env python3
"""Convert z3alpha synthesis output to z3-shinka ``shared_result.json``."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

_EXAMPLES_DIR = Path(__file__).resolve().parent
if str(_EXAMPLES_DIR) not in sys.path:
    sys.path.insert(0, str(_EXAMPLES_DIR))

from result_schema import (  # noqa: E402
    build_shared_result,
    instance_id_from_path,
    normalize_z3alpha_status,
    write_shared_result_artifact,
)
from run_config import TEST_BENCHMARK_DIR, TRAIN_BENCHMARK_DIR  # noqa: E402


def _read_portfolio_strategies(run_dir: Path) -> list[str]:
    selected = run_dir / "linear_selected_strategies.csv"
    if not selected.is_file():
        raise FileNotFoundError(f"Missing {selected}")
    rows = list(csv.DictReader(selected.read_text(encoding="utf-8").splitlines()))
    strats = [r["strat"].strip() for r in rows if r.get("strat")]
    if not strats:
        raise ValueError(f"No strategies in {selected}")
    return strats


def _load_per_benchmark(run_dir: Path) -> dict[str, dict[str, dict]]:
    path = run_dir / "linear_strategy_per_benchmark.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Missing {path}")
    by_strat: dict[str, dict[str, dict]] = defaultdict(dict)
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            strat = row["strat"]
            bench = row["benchmark"]
            result, solved = normalize_z3alpha_status(row.get("status", ""))
            by_strat[strat][bench] = {
                "result": result,
                "solved": solved,
                "solve_time": float(row.get("time_s") or 0.0),
                "status": row.get("status"),
            }
    return by_strat


def _count_solver_evaluations(run_dir: Path) -> int:
    path = run_dir / "linear_strategy_per_benchmark.csv"
    if not path.is_file():
        return 0
    with path.open(encoding="utf-8") as f:
        return sum(1 for _ in csv.DictReader(f))


def _portfolio_rows(
    strategies: list[str],
    per_strat: dict[str, dict[str, dict]],
    benchmark_paths: list[Path],
) -> list[dict]:
    rows: list[dict] = []
    for bench_path in benchmark_paths:
        bench_key = str(bench_path.resolve())
        arm_results = []
        portfolio_solved = False
        portfolio_result = "unknown"
        portfolio_time = 0.0
        for strat in strategies:
            arm = per_strat.get(strat, {}).get(bench_key)
            if arm is None:
                arm = per_strat.get(strat, {}).get(str(bench_path))
            if arm is None:
                arm = {
                    "result": "error",
                    "solved": False,
                    "solve_time": 0.0,
                    "status": "missing",
                }
            arm_results.append(
                {
                    "tactic_chain": [strat],
                    "result": arm["result"],
                    "solved": arm["solved"],
                    "solve_time": arm["solve_time"],
                }
            )
            if not portfolio_solved and arm["solved"]:
                portfolio_solved = True
                portfolio_result = arm["result"]
                portfolio_time = arm["solve_time"]
        rows.append(
            {
                "instance_id": instance_id_from_path(bench_path),
                "instance": str(bench_path.resolve()),
                "result": portfolio_result,
                "solved": portfolio_solved,
                "solve_time": portfolio_time,
                "arm_results": arm_results,
            }
        )
    return rows


def _benchmark_list(benchmark_dir: Path) -> list[Path]:
    paths = sorted(benchmark_dir.resolve().glob("*.smt2"))
    if not paths:
        raise ValueError(f"No benchmarks in {benchmark_dir}")
    return paths


def export_train_portfolio(
    run_dir: Path,
    *,
    method: str,
    prior_context: bool,
    benchmark_dir: Path,
    timeout_ms: int,
    output: Path,
) -> dict:
    strategies = _read_portfolio_strategies(run_dir)
    per_strat = _load_per_benchmark(run_dir)
    benchmarks = _benchmark_list(benchmark_dir)
    instance_rows = _portfolio_rows(strategies, per_strat, benchmarks)
    eval_count = _count_solver_evaluations(run_dir)
    synth = (run_dir / "synthesized_strategy.txt").read_text(encoding="utf-8").strip()
    payload = build_shared_result(
        method=method,  # type: ignore[arg-type]
        split="train",
        benchmark_dir=benchmark_dir,
        timeout_ms=timeout_ms,
        instance_rows=instance_rows,
        prior_context=prior_context,
        solver_evaluation_count=eval_count,
        extra={
            "z3alpha_run_dir": str(run_dir.resolve()),
            "synthesized_strategy": synth,
            "selected_strategies": strategies,
        },
    )
    write_shared_result_artifact(output, payload)
    return payload


def export_test_holdout(
    run_dir: Path,
    *,
    method: str,
    prior_context: bool,
    benchmark_dir: Path,
    timeout_s: int,
    z3path: str,
    output: Path,
    workers: int = 2,
) -> dict:
    from z3alpha.evaluator import SolverEvaluator

    strategy = (run_dir / "synthesized_strategy.txt").read_text(encoding="utf-8").strip()
    benches = [str(p) for p in _benchmark_list(benchmark_dir)]
    evaluator = SolverEvaluator(
        z3path,
        benches,
        timeout_s,
        batch_size=workers,
    )
    raw = evaluator.evaluate(strategy)
    instance_rows = []
    for path_str, (solved, runtime, result_str) in zip(benches, raw):
        if solved:
            result, solved_norm = normalize_z3alpha_status(result_str)
        else:
            result, solved_norm = "unknown", False
        instance_rows.append(
            {
                "instance_id": instance_id_from_path(path_str),
                "instance": str(Path(path_str).resolve()),
                "result": result,
                "solved": solved_norm,
                "solve_time": float(runtime),
                "arm_results": [
                    {
                        "tactic_chain": [strategy],
                        "result": result,
                        "solved": solved_norm,
                        "solve_time": float(runtime),
                    }
                ],
            }
        )
    payload = build_shared_result(
        method=method,  # type: ignore[arg-type]
        split="test",
        benchmark_dir=benchmark_dir,
        timeout_ms=timeout_s * 1000,
        instance_rows=instance_rows,
        prior_context=prior_context,
        solver_evaluation_count=len(benches),
        extra={
            "z3alpha_run_dir": str(run_dir.resolve()),
            "synthesized_strategy": strategy,
            "holdout_eval": True,
        },
    )
    write_shared_result_artifact(output, payload)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Export z3alpha run to shared_result.json")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument(
        "--split",
        choices=("train", "test"),
        default="train",
        help="train: read stage-1 CSVs; test: evaluate synthesized_strategy on holdout",
    )
    parser.add_argument(
        "--method",
        choices=("uct_mcts", "puct_mcts"),
        required=True,
    )
    parser.add_argument("--prior-context", action="store_true")
    parser.add_argument("--benchmark-dir", type=Path, default=None)
    parser.add_argument("--timeout-s", type=int, default=None)
    parser.add_argument("--z3path", type=str, default=None)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()

    if args.split == "train":
        bench = args.benchmark_dir or TRAIN_BENCHMARK_DIR
        timeout_ms = (args.timeout_s or 10) * 1000
        export_train_portfolio(
            args.run_dir,
            method=args.method,
            prior_context=args.prior_context,
            benchmark_dir=bench,
            timeout_ms=timeout_ms,
            output=args.output,
        )
    else:
        bench = args.benchmark_dir or TEST_BENCHMARK_DIR
        timeout_s = args.timeout_s or 10
        z3 = args.z3path or "z3"
        export_test_holdout(
            args.run_dir,
            method=args.method,
            prior_context=args.prior_context,
            benchmark_dir=bench,
            timeout_s=timeout_s,
            z3path=z3,
            output=args.output,
        )
    print(json.dumps({"wrote": str(args.output.resolve())}))


if __name__ == "__main__":
    main()