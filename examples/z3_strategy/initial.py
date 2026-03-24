"""Z3 SMT/SAT Solver Strategy Synthesis - Baseline Implementation

This module provides a baseline Z3 strategy for solving SMT-LIB instances.
The EVOLVE-BLOCK contains the strategy selection logic that will be improved by mutation.
"""

import z3
import time
import json
import sys
import argparse
import subprocess
import os
from run_config import INSTANCE_TIMEOUT_MS

# Available Z3 tactics for composition
AVAILABLE_TACTICS = [
    "skip",
    "fail",
    "simplify",
    "solve-eqs",
    "propagate-values",
    "elim-uncnstr",
    "ctx-solver-simplify",
    "split-clause",
    "aig",
    "bit-blast",
    "bv1-blast",
    "qfbv",
    "nlsat",
    "qe",
    "qfnra-nlsat",
    "sat",
    "smt",
]


def available_tactics_list():
    """Return the list of available tactics as a formatted string for LLM guidance."""
    return ", ".join(AVAILABLE_TACTICS)


def _remaining_ms(start_time: float, budget_ms: int) -> int:
    """Return remaining wall-clock budget in milliseconds."""
    elapsed_ms = int((time.perf_counter() - start_time) * 1000)
    return max(0, budget_ms - elapsed_ms)


def get_strategy():
    """
    Get the Z3 solving strategy configuration.
    
    The EVOLVE-BLOCK below is the mutation target. Start simple with smt.
    The LLM can evolve this to add preprocessing tactics and compose them sequentially with Then.
    
    Returns:
        dict: Strategy configuration.
    """
    # EVOLVE-BLOCK-START
    primary_tactics = ["smt"]
    # EVOLVE-BLOCK-END

    return {
        "primary_tactics": primary_tactics,
    }


def _build_pipeline_tactic(ctx, tactic_names):
    """Build a sequential tactic pipeline using Then composition."""
    if not tactic_names:
        return z3.Tactic("smt", ctx=ctx)

    names = [name for name in tactic_names if isinstance(name, str) and name.strip()]
    if not names:
        return z3.Tactic("smt", ctx=ctx)

    # Ensure smt is the final tactic for cleanliness
    if names[-1] != "smt":
        names = names + ["smt"]

    tactics = [z3.Tactic(name, ctx=ctx) for name in names]
    combined = tactics[0]
    for tactic in tactics[1:]:
        combined = z3.Then(combined, tactic)
    return combined


def _build_strategy_tactic(ctx, timeout_ms):
    """Create a tactic pipeline from the strategy config using Then composition only."""
    cfg = get_strategy()
    primary = cfg.get("primary_tactics", ["smt"])
    tactic = _build_pipeline_tactic(ctx, primary)
    return tactic


def _solve_instance_internal(instance_path, timeout_ms=INSTANCE_TIMEOUT_MS):
    """
    Solve a single SMT-LIB instance using the evolved tactic strategy.
    
    Args:
        instance_path (str): Path to the SMT-LIB2 file
        timeout_ms (int): Timeout in milliseconds
    
    Returns:
        dict: Statistics with solve result and timing information
    """
    stats = {
        'instance': instance_path,
        'timeout_ms': timeout_ms,
        'solve_time': 0.0,
        'result': 'unknown',
        'solved': False,
        'error': None,
    }
    
    start_total = time.perf_counter()

    try:
        # Read and parse the SMT-LIB file
        with open(instance_path, 'r') as f:
            content = f.read()

        if _remaining_ms(start_total, timeout_ms) <= 0:
            stats['result'] = 'unknown'
            stats['solved'] = False
            stats['solve_time'] = time.perf_counter() - start_total
            return stats
        
        ctx = z3.Context()
        assertions = z3.parse_smt2_string(content, ctx=ctx)

        if _remaining_ms(start_total, timeout_ms) <= 0:
            stats['result'] = 'unknown'
            stats['solved'] = False
            stats['solve_time'] = time.perf_counter() - start_total
            return stats
        
        # Build the evolved tactic pipeline
        remaining_ms = _remaining_ms(start_total, timeout_ms)
        if remaining_ms <= 0:
            stats['result'] = 'unknown'
            stats['solved'] = False
            stats['solve_time'] = time.perf_counter() - start_total
            return stats
        
        tactic = _build_strategy_tactic(ctx, remaining_ms)
        goal = z3.Goal(ctx=ctx)
        for assertion in assertions:
            goal.add(assertion)
        
        # Apply the tactic to transform the goal
        remaining_ms = _remaining_ms(start_total, timeout_ms)
        if remaining_ms <= 0:
            stats['result'] = 'unknown'
            stats['solved'] = False
            stats['solve_time'] = time.perf_counter() - start_total
            return stats
        
        try:
            applied = tactic(goal)
        except Exception:
            # If tactic fails, fall back to direct solving on original assertions
            applied = [goal]
        
        # Solve the resulting goals
        s = z3.Solver(ctx=ctx)
        remaining_ms = _remaining_ms(start_total, timeout_ms)
        if remaining_ms <= 0:
            stats['result'] = 'unknown'
            stats['solved'] = False
            stats['solve_time'] = time.perf_counter() - start_total
            return stats
        
        s.set(timeout=remaining_ms)
        for subgoal in applied:
            s.add(subgoal.as_expr())
        
        result = s.check()
        stats['solve_time'] = time.perf_counter() - start_total
        
        # Interpret the result
        if result == z3.sat:
            stats['result'] = 'sat'
            stats['solved'] = True
        elif result == z3.unsat:
            stats['result'] = 'unsat'
            stats['solved'] = True
        else:  # z3.unknown
            stats['result'] = 'unknown'
            stats['solved'] = False
            
    except Exception as e:
        stats['error'] = str(e)
        stats['result'] = 'error'
        stats['solved'] = False

    if stats['solve_time'] == 0.0:
        stats['solve_time'] = time.perf_counter() - start_total
    
    return stats


def solve_instance(instance_path, timeout_ms=INSTANCE_TIMEOUT_MS):
    """Solve one instance with a strict wall-clock timeout budget."""
    start = time.perf_counter()
    cmd = [
        sys.executable,
        __file__,
        "--_solve_instance",
        "--instance_path",
        instance_path,
        "--timeout_ms",
        str(timeout_ms),
    ]

    # Generated programs run from results/...; ensure shared config imports resolve.
    env = os.environ.copy()
    strategy_dir = os.path.abspath(os.path.join(os.getcwd(), "examples", "z3_strategy"))
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        strategy_dir
        if not existing_pythonpath
        else strategy_dir + os.pathsep + existing_pythonpath
    )

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_ms / 1000.0,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return {
            'instance': instance_path,
            'timeout_ms': timeout_ms,
            'solve_time': time.perf_counter() - start,
            'result': 'unknown',
            'solved': False,
            'error': None,
        }

    if proc.returncode != 0:
        stderr_text = (proc.stderr or "").strip()
        return {
            'instance': instance_path,
            'timeout_ms': timeout_ms,
            'solve_time': time.perf_counter() - start,
            'result': 'error',
            'solved': False,
            'error': stderr_text or f"Solver subprocess failed with code {proc.returncode}",
        }

    stdout_text = (proc.stdout or "").strip()
    try:
        stats = json.loads(stdout_text)
    except json.JSONDecodeError:
        return {
            'instance': instance_path,
            'timeout_ms': timeout_ms,
            'solve_time': time.perf_counter() - start,
            'result': 'error',
            'solved': False,
            'error': "Solver subprocess returned non-JSON output",
        }

    if stats.get('solve_time', 0.0) == 0.0:
        stats['solve_time'] = time.perf_counter() - start
    return stats


def run_experiment(**kwargs):
    """
    Main entry point called by the evaluator.
    
    This function is invoked by the evaluation harness with:
    - instance_path: Path to an SMT-LIB instance to solve
    - timeout_ms: Timeout in milliseconds
    
    Returns:
        dict: Statistics dictionary from solve_instance
    """
    instance_path = kwargs.get('instance_path')
    timeout_ms = kwargs.get('timeout_ms', INSTANCE_TIMEOUT_MS)
    
    if not instance_path:
        raise ValueError("instance_path must be provided")
    
    return solve_instance(instance_path, timeout_ms)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--_solve_instance", action="store_true")
    parser.add_argument("--instance_path", type=str)
    parser.add_argument("--timeout_ms", type=int, default=INSTANCE_TIMEOUT_MS)
    args, _ = parser.parse_known_args()

    if args._solve_instance and args.instance_path:
        result = _solve_instance_internal(args.instance_path, args.timeout_ms)
        print(json.dumps(result), flush=True)
