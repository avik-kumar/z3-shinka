"""Shared result record helpers for Z3 strategy runs (pre-Stage 1b)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import z3


def sha256_benchmark_dir(benchmark_dir: Path) -> str:
    """Stable hash over sorted instance basenames and file contents."""
    benchmark_dir = benchmark_dir.resolve()
    h = hashlib.sha256()
    for smt in sorted(benchmark_dir.glob("*.smt2")):
        h.update(smt.name.encode("utf-8"))
        h.update(b"\0")
        h.update(smt.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def z3_version_string() -> str:
    return z3.get_version_string()


def write_shared_result(
    results_dir: str | Path,
    *,
    split: str,
    dataset_hash: str,
    metrics: dict[str, Any],
    program_path: str,
    method: str = "shinka_1a",
    prior_context: bool = False,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Write shared_result.json next to Shinka metrics."""
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "method": method,
        "prior_context": prior_context,
        "split": split,
        "dataset_hash": dataset_hash,
        "z3_version": z3_version_string(),
        "program_path": program_path,
        "combined_score": metrics.get("combined_score"),
        "public": metrics.get("public"),
        "private": metrics.get("private"),
        "solver_evaluation_count": metrics.get("solver_evaluation_count"),
        "cache_hits": metrics.get("cache_hits", 0),
        "cache_misses": metrics.get("cache_misses", 0),
    }
    if extra:
        payload.update(extra)
    out = results_dir / "shared_result.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out