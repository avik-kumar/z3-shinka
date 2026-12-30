"""Single source of truth for Z3 strategy evolution runtime settings."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

_REPO_ROOT = Path(__file__).resolve().parents[2]

# Dataset / evaluation (train/test at data/qfnia_dev).
_DATASET_ROOT = _REPO_ROOT / "data" / "qfnia_dev"
_TRAIN_BENCHMARK_DIR = _DATASET_ROOT / "train" / "benchmarks"
_TEST_BENCHMARK_DIR = _DATASET_ROOT / "test" / "benchmarks"
_SPLIT_SUMMARY_PATH = _DATASET_ROOT / "split_summary.json"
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
TEST_DIR = TEST_BENCHMARK_DIR
DATASET_ROOT = str(_DATASET_ROOT)
SPLIT_SUMMARY_PATH = _SPLIT_SUMMARY_PATH
LOGIC = "QF_NIA"
ARM_CACHE_DIR = _REPO_ROOT / ".cache" / "arm_eval"

MAX_SMT_INSTANCES: Optional[int] = None
INSTANCE_TIMEOUT_MS = 10000

NUM_GENERATIONS = 20
MAX_PARALLEL_JOBS = 1
MAX_PATCH_ATTEMPTS = 8

LLM_MODELS = ["openrouter/free"]
LLM_TEMPERATURES = [0.15, 0.25]
LLM_MAX_TOKENS = 4096

EVAL_WALL_TIMEOUT: Optional[str] = None

_SCRIPTS_DIR = _REPO_ROOT / "scripts"


def read_split_summary() -> dict:
    if not SPLIT_SUMMARY_PATH.is_file():
        return {}
    return json.loads(SPLIT_SUMMARY_PATH.read_text(encoding="utf-8"))


def apply_runtime_environment() -> None:
    """Process-wide settings (Linux python shim; instance cap is a CLI flag)."""
    os.environ.pop("MAX_SMT_INSTANCES", None)
    if _SCRIPTS_DIR.is_dir():
        path = os.environ.get("PATH", "")
        scripts = str(_SCRIPTS_DIR)
        if scripts not in path.split(os.pathsep):
            os.environ["PATH"] = scripts + os.pathsep + path