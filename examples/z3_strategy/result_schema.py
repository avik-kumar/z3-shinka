"""Shared evaluation result schema for z3-shinka and z3alpha runners.

Top-level ``shared_result.json`` fields used across methods. Optional cache and
budget fields are populated when arm cache / budget tracker are wired (Phase 3+).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Optional

# Optional top-level keys (all may be omitted on older artifacts).
OPTIONAL_TOP_LEVEL_KEYS = (
    "split",
    "dataset_hash",
    "cache_hits",
    "cache_misses",
    "budget_solver_evals",
)

DEFAULT_CACHE_COUNTERS = {"cache_hits": 0, "cache_misses": 0}


def sha256_benchmark_dir(benchmark_dir: str | Path) -> str:
    """Content hash over sorted .smt2 files under benchmark_dir (flat or nested)."""
    root = Path(benchmark_dir)
    if not root.exists():
        raise FileNotFoundError(f"Benchmark directory not found: {benchmark_dir}")

    digest = hashlib.sha256()
    smt_paths = sorted(root.rglob("*.smt2"))
    if not smt_paths:
        raise ValueError(f"No .smt2 files under {benchmark_dir}")

    for path in smt_paths:
        rel = path.relative_to(root).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def default_shared_metadata(
    *,
    split: Optional[str] = None,
    dataset_hash: Optional[str] = None,
    cache_hits: int = 0,
    cache_misses: int = 0,
    budget_solver_evals: Optional[int] = None,
) -> dict[str, Any]:
    """Return optional top-level metadata with sane defaults for dev smoke runs."""
    return {
        "split": split,
        "dataset_hash": dataset_hash,
        "cache_hits": int(cache_hits),
        "cache_misses": int(cache_misses),
        "budget_solver_evals": budget_solver_evals,
    }


def solver_evaluation_count(per_instance_rows: list[Mapping[str, Any]]) -> int:
    """Count arms actually executed (one row per arm in each instance's arm_results)."""
    total = 0
    for row in per_instance_rows:
        arm_results = row.get("arm_results")
        if isinstance(arm_results, list):
            total += len(arm_results)
    return total


def merge_shared_result(
    metrics: Mapping[str, Any],
    *,
    split: Optional[str] = None,
    benchmark_dir: Optional[str | Path] = None,
    dataset_hash: Optional[str] = None,
    cache_hits: int = 0,
    cache_misses: int = 0,
    budget_solver_evals: Optional[int] = None,
) -> dict[str, Any]:
    """Build a shared_result-shaped dict from evaluate metrics + metadata."""
    private = dict(metrics.get("private") or {})
    per_instance = private.get("per_instance_results") or []
    resolved_hash = dataset_hash
    if resolved_hash is None and benchmark_dir is not None:
        resolved_hash = sha256_benchmark_dir(benchmark_dir)

    payload: dict[str, Any] = {
        "combined_score": metrics.get("combined_score"),
        "public": metrics.get("public"),
        "private": private,
        "extra_data": metrics.get("extra_data"),
        **default_shared_metadata(
            split=split,
            dataset_hash=resolved_hash,
            cache_hits=cache_hits,
            cache_misses=cache_misses,
            budget_solver_evals=budget_solver_evals,
        ),
        "solver_evaluation_count": solver_evaluation_count(per_instance),
    }
    return payload


def write_shared_result(path: str | Path, payload: Mapping[str, Any]) -> None:
    """Write shared_result JSON next to evaluate metrics."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
        f.write("\n")