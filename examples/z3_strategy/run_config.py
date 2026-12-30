"""Single source of truth for Z3 strategy evolution runtime settings."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

_REPO_ROOT = Path(__file__).resolve().parents[2]

# Dataset/evaluation settings (disjoint train / test under data/qf_nia_dev).
DATASET_ROOT = _REPO_ROOT / "data" / "qf_nia_dev"
TRAIN_BENCHMARK_DIR = DATASET_ROOT / "train" / "benchmarks"
TEST_BENCHMARK_DIR = DATASET_ROOT / "test" / "benchmarks"
SPLIT_SUMMARY_PATH = DATASET_ROOT / "split_summary.json"
BENCHMARK_DIR = str(TRAIN_BENCHMARK_DIR)
TEST_DIR = str(TEST_BENCHMARK_DIR)
LOGIC = "QF_NIA"
ARM_CACHE_DIR = _REPO_ROOT / ".cache" / "arm_eval"

MAX_SMT_INSTANCES: Optional[int] = None
INSTANCE_TIMEOUT_MS = 10000

NUM_GENERATIONS = 20
MAX_PARALLEL_JOBS = 1
MAX_PATCH_ATTEMPTS = 8

LLM_MODELS = ["qwen/qwen3-coder-next"]
LLM_TEMPERATURES = [0.2]
LLM_MAX_TOKENS = 2048

EVAL_WALL_TIMEOUT: Optional[str] = None

_SCRIPTS_DIR = _REPO_ROOT / "scripts"


def read_split_summary() -> dict:
    if not SPLIT_SUMMARY_PATH.is_file():
        return {}
    return json.loads(SPLIT_SUMMARY_PATH.read_text(encoding="utf-8"))


def apply_runtime_environment() -> None:
    """Process-wide settings for Linux Shinka jobs (python shim, no text feedback env)."""
    os.environ.pop("MAX_SMT_INSTANCES", None)
    if _SCRIPTS_DIR.is_dir():
        path = os.environ.get("PATH", "")
        scripts = str(_SCRIPTS_DIR)
        if scripts not in path.split(os.pathsep):
            os.environ["PATH"] = scripts + os.pathsep + path