"""Shared evaluation result helpers (dataset hashes, shared_result.json)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

# Documented optional top-level keys on shared_result.json artifacts.
OPTIONAL_TOP_LEVEL_KEYS = (
    "split",
    "dataset_hash",
    "cache_hits",
    "cache_misses",
    "budget_solver_evals",
    "solver_evaluation_count",
)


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