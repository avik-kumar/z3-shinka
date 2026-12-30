"""Quick local runner for Z3 strategy synthesis evolution.

Usage:
    python examples/z3_strategy/run_evo.py [--simple-composition | --complex-composition]
"""

import argparse
import os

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
from initial import available_tactics_list


COMPOSITION_MODE_ENV = "Z3_COMPOSITION_MODE"
DEFAULT_PATCH_TYPES = ["diff"]
DEFAULT_PATCH_TYPE_PROBS = [1.0]


def build_task_sys_msg(composition_mode: str) -> str:
    """Build system prompt for tactic evolution with selected composition mode."""
    if composition_mode == "complex":
        mode_rules = """
    COMPOSITION MODE (COMPLEX):
    - You may evolve these structured fields in EVOLVE-BLOCK:
      mode, primary_tactics, fallback_tactics, use_tryfor, tryfor_share,
      fallback_policy, max_fallbacks, force_terminal_smt, dedup_pipelines.
    - Allowed composition constructs include Then, OrElse, and TryFor.
    - Prefer richer pipelines when they improve solve-rate under timeout.
"""
    else:
        mode_rules = """
    COMPOSITION MODE (SIMPLE):
    - Keep mode="tactic" and evolve mainly primary_tactics.
    - Keep fallback_tactics empty and avoid OrElse/TryFor structures.
    - Use Then-style sequential composition only.
"""

    return f"""You are an expert in SMT/SAT solving and Z3 solver strategy synthesis.
    Evolve get_strategy() to maximize solve-rate on SMT-LIB benchmarks under strict runtime constraints.

    MUTATION TARGET:
    - Edit ONLY lines inside the EVOLVE-BLOCK in get_strategy().
    - Do not edit solve_instance() or any code outside EVOLVE-BLOCK.
    - Available tactics include: {available_tactics_list()}

{mode_rules}

    OUTPUT RULES (STRICT):
    - Include <NAME>, <DESCRIPTION>, and exactly one <DIFF> section.
    - In <DIFF>, include 2-4 SEARCH/REPLACE blocks.
    - No prose outside those required tags.
    - Preserve exact indentation/whitespace in SEARCH text.
    - Every SEARCH block must match current code verbatim.
    - Every REPLACE block must change executable behavior.
    - Each SEARCH block must be 1-3 consecutive lines copied verbatim from # Current program.
    - If unsure about exact formatting, use smaller SEARCH anchors.
    - Do not minify or reformat SEARCH text (no multiline-to-single-line list rewrites).
    - REPLACE blocks must only rewrite EVOLVE-BLOCK body lines.
    - Do not include or reference code outside EVOLVE-BLOCK in SEARCH.

    STRATEGY QUALITY RULES:
    - Prefer robust generalization across arithmetic, bit-vector, and quantified cases.
    - Every edit must change executable semantics.
    - Forbidden edits: comments-only, whitespace-only, variable renaming-only,
      reordering-only, or tactic synonyms that do not change behavior.
    - Prefer strategy candidates that are structurally different from parent; avoid near-duplicates.

    EXPLORATION POLICY:
    - Be brave: prefer substantial semantic edits over tiny tweaks.
    - Explore different tactic families (bit-blast/aig, qfbv, qe, qfnra-nlsat, sat)
      instead of repeating near-identical variants.
    - For arithmetic-heavy families (including QF_NRA-like behavior), explore
      qe/nlsat/qfnra-nlsat combinations with careful timeout control.

    Keep the function signature unchanged. Avoid crashes/timeouts.
    Per-instance timeout budget is {INSTANCE_TIMEOUT_MS} ms."""


def build_job_config() -> LocalJobConfig:
    """Create job config for local evaluation."""
    return LocalJobConfig(
        eval_program_path="examples/z3_strategy/evaluate.py",
        time=EVAL_WALL_TIMEOUT,
    )


def build_db_config() -> DatabaseConfig:
    """Create compact database config for local runs."""
    return DatabaseConfig(
        num_islands=2,
        archive_size=10,
    )


def make_evo_config(
    *,
    composition_mode: str = "simple",
    num_generations: int = NUM_GENERATIONS,
    temperatures: list[float] | None = None,
    results_dir: str | None = None,
    init_program_path: str = "examples/z3_strategy/initial.py",
) -> EvolutionConfig:
    """Create single-phase evolution config with selected composition mode."""
    effective_temperatures = temperatures if temperatures is not None else LLM_TEMPERATURES
    return EvolutionConfig(
        task_sys_msg=build_task_sys_msg(composition_mode),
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
    """Parse CLI flags for composition mode."""
    parser = argparse.ArgumentParser()
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--simple-composition",
        action="store_true",
        help="Use Then-only tactic composition (default).",
    )
    mode_group.add_argument(
        "--complex-composition",
        action="store_true",
        help="Allow Then + OrElse + TryFor strategy structures.",
    )
    return parser.parse_args()


def main():
    """Run single-phase local evolution test on Z3 strategy synthesis."""
    args = parse_args()
    composition_mode = "complex" if args.complex_composition else "simple"

    apply_runtime_environment()
    os.environ[COMPOSITION_MODE_ENV] = composition_mode

    job_config = build_job_config()
    db_config = build_db_config()
    evo_config = make_evo_config(composition_mode=composition_mode)

    summary = load_split_summary()
    train_hash = dataset_hash_for_split("train")
    test_hash = dataset_hash_for_split("test")

    print(f"composition_mode={composition_mode}")
    print(f"temperatures={LLM_TEMPERATURES}")
    print(f"patch_types={DEFAULT_PATCH_TYPES}")
    print(f"patch_type_probs={DEFAULT_PATCH_TYPE_PROBS}")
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

    # Create and run the evolution
    runner = EvolutionRunner(
        evo_config=evo_config,
        job_config=job_config,
        db_config=db_config,
        verbose=True,
    )
    
    runner.run()


if __name__ == "__main__":
    main()
