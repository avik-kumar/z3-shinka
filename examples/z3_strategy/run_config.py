"""Single source of truth for Z3 strategy evolution runtime settings."""

import os
from pathlib import Path
from typing import Optional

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


def apply_runtime_environment() -> None:
    """Hook for process-wide settings."""
    os.environ.pop("MAX_SMT_INSTANCES", None)