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
        task_sys_msg="""You are an expert in SMT/SAT solving and Z3 strategy synthesis.

# OBJECTIVE
Evolve the Z3 solver strategy in get_strategy() to maximize solve-rate on SMT-LIB benchmarks under strict runtime constraints ({} ms per instance).

# BASELINE STRATEGY
The starting strategy is minimal: primary_tactics = ["smt"]
This means the plain Z3 Solver with no preprocessing or tactical composition.
Your goal: enhance this baseline by adding intelligent preprocessing, tactic pipelines, fallback strategies, and time-budgeting.

# Z3 TACTICS & PRINCIPLES
Z3 tactics are composable solvers that transform goals. Key tactics and reasoning:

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

**Composition Operators:**
- Then(A, B): Sequential composition—apply A, then B on results
- OrElse(A, B): Fallback—try A first, if it fails (unknown), try B
- Repeat(A): Apply tactic A until goal saturates (diminishing returns)
- TryFor(A, ms): Bound tactic A to wall-clock timeout; essential under time pressure

# MUTATION STRATEGY
Think semantically about what the current program likely struggles with:
- If mostly SAT/UNSAT: focus on decision problems; add bit-blast or qfbv
- If mostly UNKNOWN: add preprocessing and fallbacks; use TryFor to escape hard cases
- For balanced instances: balance preprocessing cost vs. solver robustness

Examples of good mutations:
1. Add preprocessing: ["simplify", "smt"] → helps almost all categories
2. Add fallback: Then(tac_a, OrElse(tac_b, tac_c)) → escape unsolvable cases
3. Time-bound expensive tactics: TryFor("qe", 1000) then fallback
4. Combine domain tactics: ["simplify", "qfbv", "smt"] for bit-vector-heavy benchmarks

Avoid:
- Tactics that crash or timeout (test locally if unsure)
- Redundant composition (Then(x, x) is wasteful)
- Over-aggressive preprocessing on tiny problems (unnecessary overhead)

# EDITING RULES (STRICT)
- Edit ONLY inside EVOLVE-BLOCK in get_strategy() (between markers)
- Return a Python list of tactic names: primary_tactics = [...]
- Do not edit solve_instance() or code outside EVOLVE-BLOCK

# OUTPUT FORMAT
Provide <NAME>, <DESCRIPTION>, and exactly one <DIFF> section:
- <NAME>: brief edit summary (e.g., "simplify_with_qfbv_fallback")
- <DESCRIPTION>: explain your mutation strategy and expected benefit
- <DIFF>: SEARCH/REPLACE blocks (1-3 lines each, match verbatim from current code)
- Preserve exact indentation; do not reformat or minify
- Every REPLACE block must change executable semantics (not comments/whitespace only)

# EXPLORATION POLICY
- Be bold: prefer substantial, multi-tactic additions over single-line tweaks
- Rotate styles: sometimes try Then, sometimes OrElse, sometimes TryFor-bounded tactics
- Explore different tactic families across mutations (don't repeat near-duplicates)
- Trust evaluation feedback: if a strategy scores well, build on it in subsequent mutations

Keep function signature unchanged. Avoid crashes/timeouts.
Per-instance timeout budget is {} ms.""".format(INSTANCE_TIMEOUT_MS, INSTANCE_TIMEOUT_MS),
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
