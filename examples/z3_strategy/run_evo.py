"""Local runner for Stage 1a virtual-union Z3 strategy baseline.

Usage:
    python examples/z3_strategy/run_evo.py
    python examples/z3_strategy/run_evo.py --max_instances 5
    python examples/z3_strategy/run_evo.py --max_instances 5 --num_generations 2
"""

import argparse
from pathlib import Path

from shinka.core import EvolutionRunner, EvolutionConfig
from shinka.database import DatabaseConfig
from shinka.launch import LocalJobConfig
from run_config import (
    DATASET_ROOT,
    INSTANCE_TIMEOUT_MS,
    NUM_GENERATIONS,
    MAX_PARALLEL_JOBS,
    MAX_PATCH_ATTEMPTS,
    LLM_MODELS,
    LLM_TEMPERATURES,
    LLM_MAX_TOKENS,
    EVAL_WALL_TIMEOUT,
    TRAIN_BENCHMARK_DIR,
    TEST_BENCHMARK_DIR,
    apply_runtime_environment,
    dataset_hash_for_split,
    load_split_summary,
)
from initial import available_tactics_list, MAX_ARMS, MAX_TACTICS_PER_ARM


DEFAULT_PATCH_TYPES = ["diff"]
DEFAULT_PATCH_TYPE_PROBS = [1.0]


def build_task_sys_msg() -> str:
    """Task text for a Stage 1a virtual-union portfolio of Then arms on QF_NIA."""
    return f"""You are evolving a Z3 tactic portfolio for quantifier-free nonlinear integer arithmetic (QF_NIA).

Edit only the EVOLVE-BLOCK. Return portfolio_arms as a non-empty list of arms (at most {MAX_ARMS} arms). Each arm is a non-empty Then-chain of at most {MAX_TACTICS_PER_ARM} names from: {available_tactics_list()}.
Fitness uses virtual union (Stage 1a): each arm is tried alone with a full {INSTANCE_TIMEOUT_MS} ms budget; the instance is solved if any arm solves; remaining arms are skipped after the first success. Prefer 2-3 diverse short arms that cover different instances (e.g. qfnia vs smt vs nla2bv+smt). Do not always use the maximum number of arms. Do not add tactic parameters, probes, OrElse, TryFor, free-form strategy strings, or evolved timeouts.
Maximize solve rate. combined_score is solved/n. par10_avg is recorded for visibility; selection does not use it, and a lower PAR10 is not the objective.
Do not crash. An unknown tactic name or empty arm fails that instance.
Per-arm budget is {INSTANCE_TIMEOUT_MS} ms (10 seconds)."""


def build_job_config(max_instances: int | None) -> LocalJobConfig:
    """Create job config for local evaluation."""
    extra = {}
    if max_instances is not None:
        extra["max_instances"] = max_instances
    return LocalJobConfig(
        eval_program_path="examples/z3_strategy/evaluate.py",
        time=EVAL_WALL_TIMEOUT,
        extra_cmd_args=extra,
    )


def build_db_config() -> DatabaseConfig:
    """Create compact database config for local runs."""
    return DatabaseConfig(
        num_islands=2,
        archive_size=10,
    )


def make_evo_config(
    *,
    num_generations: int = NUM_GENERATIONS,
    temperatures: list[float] | None = None,
    results_dir: str | None = None,
    init_program_path: str = "examples/z3_strategy/initial.py",
) -> EvolutionConfig:
    """Create the Stage 1a virtual-union evolution config (no embedding / novelty)."""
    effective_temperatures = temperatures if temperatures is not None else LLM_TEMPERATURES
    return EvolutionConfig(
        task_sys_msg=build_task_sys_msg(),
        language="python",
        init_program_path=init_program_path,
        job_type="local",
        patch_types=DEFAULT_PATCH_TYPES,
        patch_type_probs=DEFAULT_PATCH_TYPE_PROBS,
        num_generations=num_generations,
        max_parallel_jobs=MAX_PARALLEL_JOBS,
        llm_models=LLM_MODELS,
        llm_kwargs={"temperatures": effective_temperatures, "max_tokens": LLM_MAX_TOKENS},
        max_patch_attempts=MAX_PATCH_ATTEMPTS,
        embedding_model=None,
        results_dir=results_dir,
    )


def parse_args() -> argparse.Namespace:
    """Parse optional smoke caps."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--max_instances",
        type=int,
        default=None,
        help="Evaluate only the first N train files (default: every file).",
    )
    parser.add_argument(
        "--num_generations",
        type=int,
        default=None,
        help=f"Evolution generations (default: {NUM_GENERATIONS}).",
    )
    return parser.parse_args()


def main():
    """Run single-phase local evolution on Z3 strategy synthesis."""
    args = parse_args()
    apply_runtime_environment()

    job_config = build_job_config(args.max_instances)
    db_config = build_db_config()
    num_generations = (
        args.num_generations if args.num_generations is not None else NUM_GENERATIONS
    )
    evo_config = make_evo_config(num_generations=num_generations)

    summary = load_split_summary()
    train_hash = dataset_hash_for_split("train")
    test_hash = dataset_hash_for_split("test")
    if not Path(TRAIN_BENCHMARK_DIR).is_dir():
        print(f"WARNING: train benchmarks missing at {TRAIN_BENCHMARK_DIR}")

    print(f"models={LLM_MODELS}")
    print(f"num_generations={num_generations}")
    print(f"temperatures={LLM_TEMPERATURES}")
    print(f"max_tokens={LLM_MAX_TOKENS}")
    print(f"max_instances={args.max_instances}")
    print(f"patch_types={DEFAULT_PATCH_TYPES}")
    print(f"patch_type_probs={DEFAULT_PATCH_TYPE_PROBS}")
    print(f"max_parallel_jobs={MAX_PARALLEL_JOBS}")
    print("embedding_model=None")
    print("eval_mode=virtual_union")
    print("dataset_split=train")
    print(f"dataset_root={DATASET_ROOT}")
    print(f"train_benchmark_dir={TRAIN_BENCHMARK_DIR}")
    print(f"test_benchmark_dir={TEST_BENCHMARK_DIR}")
    print(f"train_hash={train_hash}")
    print(f"test_hash={test_hash}")
    if summary:
        print(
            f"split_summary train_count={summary.get('train_count')} "
            f"test_count={summary.get('test_count')}"
        )

    runner = EvolutionRunner(
        evo_config=evo_config,
        job_config=job_config,
        db_config=db_config,
        verbose=True,
    )
    runner.run()


if __name__ == "__main__":
    main()