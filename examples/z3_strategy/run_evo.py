"""Quick local runner for Z3 strategy synthesis evolution.

Usage:
    python examples/z3_strategy/run_evo.py
"""

from shinka.core import EvolutionRunner, EvolutionConfig
from shinka.database import DatabaseConfig
from shinka.launch import LocalJobConfig
from run_config import (
    INSTANCE_TIMEOUT_MS,
    NUM_GENERATIONS,
    MAX_PARALLEL_JOBS,
    MAX_PATCH_ATTEMPTS,
    LLM_MODELS,
    LLM_TEMPERATURES,
    LLM_MAX_TOKENS,
    EVAL_WALL_TIMEOUT,
    apply_runtime_environment,
)
from initial import available_tactics_list


def main():
    """Run a quick local evolution test on Z3 strategy synthesis."""

    # Keep evaluator and runner instance limits in sync.
    apply_runtime_environment()
    
    # Minimal job config for local execution
    # Point to evaluate.py in the same directory
    job_config = LocalJobConfig(
        eval_program_path="examples/z3_strategy/evaluate.py",
        time=EVAL_WALL_TIMEOUT,
    )
    
    # Small database for quick testing
    db_config = DatabaseConfig(
        num_islands=2,
        archive_size=10,
    )
    
    # Evolution config for Z3 strategy synthesis
    evo_config = EvolutionConfig(
        task_sys_msg=f"""You are an expert in SMT/SAT solving and Z3 strategy synthesis.

# OBJECTIVE
Evolve the Z3 solver strategy in get_strategy() to maximize solve-rate on SMT-LIB benchmarks under strict runtime constraints ({INSTANCE_TIMEOUT_MS} ms per instance).

# BASELINE STRATEGY
The starting strategy is minimal: primary_tactics = ["smt"]
Your goal: enhance this baseline by composing Z3 tactics sequentially to preprocess, simplify, and solve problems more effectively.

# TACTIC BUILDING BLOCKS
You can chain any combination of these tactics in the primary_tactics list:
{available_tactics_list()}

Chain them in order: [tac1, tac2, tac3] means apply tac1, then tac2, then tac3 sequentially.

# TACTIC SEMANTICS & COMPOSITION
**Preprocessing & Simplification:**
- "simplify": Rewrites goals to reduce complexity; almost always helps
- "propagate-values": Removes redundant constraints; low cost, high impact
- "ctx-solver-simplify": Z3-specific simplification; useful for complex goals

**Domain-Specific Solvers:**
- "bit-blast": Converts bitvector problems to SAT; necessary for QF_BV
- "qfbv": Optimized for bit-vector logic; use for hardware/cryptography problems
- "qe": Quantifier elimination; essential for problems with quantifiers
- "qfnra-nlsat": Handles nonlinear arithmetic; slower but covers harder cases
- "sat": Direct SAT solving for propositional logic
- "smt": Full SMT solver; fallback for general logic

**Composition Principle:**
Tactics are applied in order using Then composition. E.g., ["simplify", "qfbv", "smt"] means:
1. Apply simplify to reduce the goal
2. Apply qfbv to handle bitvectors
3. Apply smt as a final fallback

# MUTATION STRATEGY
Think semantically about what the current program likely struggles with:
- If mostly SAT/UNSAT: focus on decision problems; add bit-blast or qfbv
- If mostly UNKNOWN: add preprocessing and additional solvers to cover hard cases
- For balanced instances: balance preprocessing cost vs. solver robustness

Examples of good mutations:
1. Add preprocessing: ["simplify", "smt"] → helps almost all categories
2. Combine domain tactics: ["simplify", "qfbv", "smt"] for bit-vector-heavy benchmarks
3. Stack preprocessing: ["simplify", "propagate-values", "smt"] for aggressive simplification
4. Domain-targeted: ["qe", "smt"] for quantified formulas

Avoid:
- Tactics that crash or timeout (test locally if unsure)
- Redundant composition (smt twice in a row is wasteful)
- Over-aggressive preprocessing on tiny problems (unnecessary overhead)

# EDITING RULES (STRICT)
- Edit ONLY inside EVOLVE-BLOCK in get_strategy() (between markers)
- Return a Python list of tactic names: primary_tactics = [...]
- Do not edit solve_instance() or code outside EVOLVE-BLOCK

# OUTPUT FORMAT
Provide <NAME>, <DESCRIPTION>, and exactly one <DIFF> section:
- <NAME>: brief edit summary (e.g., "add_qfbv_preprocessing")
- <DESCRIPTION>: explain your mutation strategy and expected benefit
- <DIFF>: SEARCH/REPLACE blocks (1-3 lines each, match verbatim from current code)
- Preserve exact indentation; do not reformat or minify
- Every REPLACE block must change executable semantics (not comments/whitespace only)

# EXPLORATION POLICY
- Be bold: prefer substantial, multi-tactic additions over single-line tweaks
- Explore different tactic families across mutations (don't repeat near-duplicates)
- Build pipelines by chaining tactics sequentially with natural ordering (e.g., simplify first, then domain-specific)
- Trust evaluation feedback: if a strategy scores well, build on it in subsequent mutations

Keep function signature unchanged. Avoid crashes/timeouts.
Per-instance timeout budget is {INSTANCE_TIMEOUT_MS} ms.""",
        language="python",
        init_program_path="examples/z3_strategy/initial.py",
        job_type="local",
        num_generations=NUM_GENERATIONS,
        max_parallel_jobs=MAX_PARALLEL_JOBS,
        llm_models=LLM_MODELS,
        llm_kwargs={"temperatures": LLM_TEMPERATURES, "max_tokens": LLM_MAX_TOKENS},
        max_patch_attempts=MAX_PATCH_ATTEMPTS,
        embedding_model=None,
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
