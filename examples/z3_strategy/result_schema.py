"""Shared evaluation result helpers (dataset hashes, shared_result.json)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence

# Documented optional top-level keys on shared_result.json artifacts.
OPTIONAL_TOP_LEVEL_KEYS = (
    "split",
    "dataset_hash",
    "cache_hits",
    "cache_misses",
    "budget_solver_evals",
    "solver_evaluation_count",
)

MethodName = Literal["shinka", "shinka_1a", "uct_mcts", "puct_mcts"]
SplitName = Literal["train", "test"]
SHARED_RESULT_VERSION = 1


def sha256_benchmark_dir(benchmark_dir: str | Path) -> str:
    """Content-addressed hash over sorted .smt2 paths and file bytes."""
    root = Path(benchmark_dir)
    if not root.exists():
        raise FileNotFoundError(f"Benchmark directory not found: {benchmark_dir}")

    digests: list[str] = []
    for smt in sorted(root.rglob("*.smt2")):
        rel = smt.relative_to(root).as_posix()
        file_hash = hashlib.sha256(smt.read_bytes()).hexdigest()
        digests.append(f"{rel}:{file_hash}")

    payload = "\n".join(digests).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def write_shared_result(
    results_dir: str | Path,
    *,
    split: str,
    dataset_hash: str,
    metrics: dict[str, Any],
    cache_hits: int,
    cache_misses: int,
    solver_evaluation_count: int,
    logic: str,
    benchmark_dir: str,
    timeout_ms: int,
    eval_mode: str,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Write shared_result.json next to metrics.json for cross-method comparison."""
    out_dir = Path(results_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "split": split,
        "dataset_hash": dataset_hash,
        "logic": logic,
        "benchmark_dir": benchmark_dir,
        "timeout_ms": timeout_ms,
        "eval_mode": eval_mode,
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "solver_evaluation_count": solver_evaluation_count,
        "budget_solver_evals": solver_evaluation_count,
        "method": "shinka",
        "prior_context": False,
        "combined_score": metrics.get("combined_score"),
        "public": metrics.get("public"),
        "private": metrics.get("private"),
    }
    if extra:
        payload.update(extra)
    path = out_dir / "shared_result.json"
    text = json.dumps(payload, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    if split == "test":
        (out_dir / "shared_result_test.json").write_text(text, encoding="utf-8")
    return path


def instance_id_from_path(path: str | Path) -> str:
    return Path(path).name


def normalize_z3alpha_status(status: str) -> tuple[str, bool]:
    """Map z3alpha CSV status to (result, solved)."""
    s = (status or "").strip().lower()
    if s in ("sat", "unsat"):
        return s, True
    if s in ("timeout", "unknown"):
        return "unknown", False
    return "error", False


def build_shared_result(
    *,
    method: MethodName,
    split: SplitName,
    benchmark_dir: Path | str,
    timeout_ms: int,
    instance_rows: Sequence[Mapping[str, Any]],
    prior_context: bool = False,
    solver_evaluation_count: int | None = None,
    cache_hits: int = 0,
    cache_misses: int = 0,
    z3_version: str | None = None,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble a z3alpha-style shared_result document."""
    bench_path = Path(benchmark_dir)
    dataset_hash = sha256_benchmark_dir(bench_path)
    solved = sum(1 for row in instance_rows if row.get("solved"))
    total = len(instance_rows)
    solve_rate = solved / total if total else 0.0

    if solver_evaluation_count is None:
        solver_evaluation_count = sum(
            len(row.get("arm_results") or []) for row in instance_rows
        )

    doc: dict[str, Any] = {
        "shared_result_version": SHARED_RESULT_VERSION,
        "method": method,
        "prior_context": prior_context,
        "split": split,
        "logic": "QF_NIA",
        "benchmark_dir": str(bench_path.resolve()),
        "dataset_hash": dataset_hash,
        "timeout_ms": timeout_ms,
        "solver_evaluation_count": solver_evaluation_count,
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "instances": list(instance_rows),
        "public": {
            "solve_rate": solve_rate,
            "solved_count": solved,
            "total_count": total,
        },
    }
    if z3_version:
        doc["z3_version"] = z3_version
    if extra:
        doc["extra"] = dict(extra)
    return doc


def write_shared_result_artifact(path: Path | str, payload: Mapping[str, Any]) -> None:
    """Write a standalone shared_result JSON file (z3alpha export path)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")