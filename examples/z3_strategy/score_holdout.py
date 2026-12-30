"""One-shot test-split evaluation for a candidate program (holdout scoring).

Typical use after evolution:
    python examples/z3_strategy/score_holdout.py \\
        --program_path results_<run>/best/main.py \\
        --run_dir results_<run>
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from run_config import TEST_BENCHMARK_DIR, dataset_hash_for_split


def main() -> int:
    parser = argparse.ArgumentParser(description="Score a program on the qfnia_dev test holdout")
    parser.add_argument(
        "--program_path",
        type=Path,
        required=True,
        help="Evolved program to evaluate (e.g. results_*/best/main.py)",
    )
    parser.add_argument(
        "--run_dir",
        type=Path,
        default=None,
        help="Evolution run directory; holdout artifacts are copied here when set",
    )
    parser.add_argument(
        "--results_dir",
        type=Path,
        default=Path("results_holdout_test"),
        help="Working directory for evaluate.py outputs",
    )
    parser.add_argument(
        "--max_instances",
        type=int,
        default=None,
        help="Limit test instances (smoke); default is all in test/benchmarks",
    )
    args = parser.parse_args()

    program_path = args.program_path.resolve()
    if not program_path.is_file():
        print(f"Program not found: {program_path}", file=sys.stderr)
        return 1

    results_dir = args.results_dir.resolve()
    results_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        str(Path(__file__).resolve().parent / "evaluate.py"),
        "--program_path",
        str(program_path),
        "--results_dir",
        str(results_dir),
        "--split",
        "test",
    ]
    if args.max_instances is not None:
        cmd.extend(["--max_instances", str(args.max_instances)])

    print(f"holdout test_dir={TEST_BENCHMARK_DIR}")
    print(f"holdout test_hash={dataset_hash_for_split('test')}")
    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0:
        return proc.returncode

    shared_test = results_dir / "shared_result_test.json"
    if args.run_dir is not None:
        run_dir = args.run_dir.resolve()
        run_dir.mkdir(parents=True, exist_ok=True)
        dest = run_dir / "shared_result_test.json"
        if shared_test.is_file():
            shutil.copy2(shared_test, dest)
            print(f"Wrote {dest}")
        shared = results_dir / "shared_result.json"
        if shared.is_file():
            shutil.copy2(shared, run_dir / "shared_result_holdout.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())