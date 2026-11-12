"""Single source of truth for Z3 strategy evolution runtime settings."""

import os
from typing import Optional

# Dataset/evaluation settings. Paths are relative to the z3-shinka repo root.
BENCHMARK_DIR = "../z3alpha/data/custom/qf_nia_leipzig_150/benchmarks"
TEST_DIR = (
    "../z3alpha/data/ijcai24/benchmarks/fastsmt_benchmarks/qf_nia/AProVE/test"
)
# None means every .smt2 file in BENCHMARK_DIR. Pass --max_instances to smoke a slice.
MAX_SMT_INSTANCES: Optional[int] = None
INSTANCE_TIMEOUT_MS = 10000

# Evolution loop settings
NUM_GENERATIONS = 20
# Keep at 1 for Stage 1a benchmarking stability (same portfolio scored ±3 under jobs=4).
MAX_PARALLEL_JOBS = 1
MAX_PATCH_ATTEMPTS = 8

# Paid OpenRouter slug. Non-thinking, so no reasoning field is required.
LLM_MODELS = ["qwen/qwen3-coder-next"]
LLM_TEMPERATURES = [0.2]
LLM_MAX_TOKENS = 2048

# Optional hard wall timeout per evaluate.py child process (e.g. "00:30:00").
# Keep None to disable scheduler-level kill.
EVAL_WALL_TIMEOUT: Optional[str] = None


def apply_runtime_environment() -> None:
    """Hook for process-wide settings. Instance cap is a CLI flag, not an env default."""
    os.environ.pop("MAX_SMT_INSTANCES", None)
