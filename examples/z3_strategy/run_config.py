"""Single source of truth for Z3 strategy evolution runtime settings."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

from result_schema import sha256_benchmark_dir

_REPO_ROOT = Path(__file__).resolve().parents[2]

# Dataset / evaluation (Phase 1 will point train/test at data/qfnia_dev).
_DATASET_ROOT = _REPO_ROOT / "data" / "qfnia_dev"
_TRAIN_BENCHMARK_DIR = _DATASET_ROOT / "train" / "benchmarks"
_TEST_BENCHMARK_DIR = _DATASET_ROOT / "test" / "benchmarks"
_SMOKE_BENCHMARK_DIR = (
    _REPO_ROOT / "examples" / "z3_strategy" / "fixtures" / "smoke" / "benchmarks"
)

if _TRAIN_BENCHMARK_DIR.is_dir():
    BENCHMARK_DIR = str(_TRAIN_BENCHMARK_DIR)
elif _SMOKE_BENCHMARK_DIR.is_dir():
    BENCHMARK_DIR = str(_SMOKE_BENCHMARK_DIR)
else:
    BENCHMARK_DIR = "tests/smt-tests"

TRAIN_BENCHMARK_DIR = str(_TRAIN_BENCHMARK_DIR)
TEST_BENCHMARK_DIR = str(_TEST_BENCHMARK_DIR)
DATASET_ROOT = str(_DATASET_ROOT)
LOGIC = "QF_NIA"
ARM_CACHE_DIR = _REPO_ROOT / ".cache" / "arm_eval"

MAX_SMT_INSTANCES: Optional[int] = None
INSTANCE_TIMEOUT_MS = 10000

# Evolution loop settings
NUM_GENERATIONS = 20
MAX_PARALLEL_JOBS = 1
MAX_PATCH_ATTEMPTS = 8

LLM_MODELS = ["openrouter/free"]
LLM_TEMPERATURES = [0.15, 0.25]
LLM_MAX_TOKENS = 4096

EVAL_WALL_TIMEOUT: Optional[str] = None

SPLIT_SUMMARY_PATH = _DATASET_ROOT / "split_summary.json"


def load_split_summary() -> dict[str, Any]:
    """Load split_summary.json if present (written by install_qfnia_dev.py)."""
    if not SPLIT_SUMMARY_PATH.is_file():
        return {}
    with SPLIT_SUMMARY_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def benchmark_dir_for_split(split: str) -> str:
    if split == "train":
        return TRAIN_BENCHMARK_DIR
    if split == "test":
        return TEST_BENCHMARK_DIR
    raise ValueError(f"split must be 'train' or 'test', got {split!r}")


def dataset_hash_for_split(split: str) -> str:
    """Prefer split_summary hashes; fall back to live directory hash."""
    summary = load_split_summary()
    key = f"{split}_hash"
    stored = summary.get(key)
    if isinstance(stored, str) and stored:
        return stored
    return sha256_benchmark_dir(benchmark_dir_for_split(split))


def apply_runtime_environment() -> None:
    """Hook for process-wide settings."""
    os.environ.pop("MAX_SMT_INSTANCES", None)