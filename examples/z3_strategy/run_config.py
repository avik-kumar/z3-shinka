"""Single source of truth for Z3 strategy evolution runtime settings."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Optional

_REPO_ROOT = Path(__file__).resolve().parents[2]

# Dataset / evaluation paths (qfnia_dev layout; populated by Phase 0 install script)
DATASET_ROOT = _REPO_ROOT / "data" / "qfnia_dev"
TRAIN_BENCHMARK_DIR = DATASET_ROOT / "train" / "benchmarks"
TEST_BENCHMARK_DIR = DATASET_ROOT / "test" / "benchmarks"
BENCHMARK_DIR = str(TRAIN_BENCHMARK_DIR)  # default for evolution / train scoring
LOGIC = "QF_NIA"

ARM_CACHE_DIR = _REPO_ROOT / ".cache" / "arm_eval"

SPLIT_SUMMARY_PATH = DATASET_ROOT / "split_summary.json"

MAX_SMT_INSTANCES = 40
INSTANCE_TIMEOUT_MS = 5000

# Evolution loop settings
NUM_GENERATIONS = 20
MAX_PARALLEL_JOBS = 4
MAX_PATCH_ATTEMPTS = 8

# LLM settings
LLM_MODELS = ["openrouter/free"]
LLM_TEMPERATURES = [0.15, 0.25]
LLM_MAX_TOKENS = 4096

# Optional hard wall timeout per evaluate.py child process (e.g. "00:30:00").
EVAL_WALL_TIMEOUT: Optional[str] = None


def load_split_summary() -> dict[str, Any]:
    """Load split_summary.json if present (written by install_qfnia_dev.py)."""
    if not SPLIT_SUMMARY_PATH.is_file():
        return {}
    with SPLIT_SUMMARY_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def sha256_benchmark_dir(benchmark_dir: Path) -> str:
    """Deterministic hash over sorted *.smt2 contents (basename + bytes)."""
    if not benchmark_dir.is_dir():
        return hashlib.sha256(b"__missing_benchmark_dir__").hexdigest()
    digest = hashlib.sha256()
    smt_files = sorted(benchmark_dir.glob("*.smt2"))
    for smt_path in smt_files:
        digest.update(smt_path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(smt_path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def benchmark_dir_for_split(split: str) -> Path:
    if split == "train":
        return TRAIN_BENCHMARK_DIR
    if split == "test":
        return TEST_BENCHMARK_DIR
    raise ValueError(f"split must be 'train' or 'test', got {split!r}")


def dataset_hash_for_split(split: str) -> str:
    """Prefer split_summary hashes; fall back to live directory hash."""
    summary = load_split_summary()
    key = f"{split}_hash"
    if isinstance(summary.get(key), str) and summary[key]:
        return summary[key]
    return sha256_benchmark_dir(benchmark_dir_for_split(split))


def apply_runtime_environment() -> None:
    """Apply shared runtime environment variables for evaluator discovery."""
    os.environ["MAX_SMT_INSTANCES"] = str(MAX_SMT_INSTANCES)
    os.environ.setdefault("Z3_BENCHMARK_DIR", BENCHMARK_DIR)