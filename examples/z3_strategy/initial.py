"""Z3 SMT/SAT Solver Strategy Synthesis - Stage 1a virtual-union portfolio.

The EVOLVE-BLOCK mutates portfolio_arms (list of Then-arms).
Evolution fitness: each arm runs alone at full timeout; instance is solved if any
arm solves; remaining arms are skipped after the first success (virtual union).
True z3.ParOr is available via evaluate.py --deploy-par-or (not used in evolution).
"""

import z3
import time
import json
import sys
import argparse
import subprocess
import os
from run_config import INSTANCE_TIMEOUT_MS

# QF_NIA tactic names used by z3alpha. Names only; no parameters.
AVAILABLE_TACTICS = [
    "simplify",
    "propagate-values",
    "ctx-simplify",
    "elim-uncnstr",
    "solve-eqs",
    "lia2card",
    "card2bv",
    "cofactor-term-ite",
    "nla2bv",
    "smt",
    "qfnia",
    "qfnra-nlsat",
]
_ALLOWED = frozenset(AVAILABLE_TACTICS)
MAX_ARMS = 4
MAX_TACTICS_PER_ARM = 5

# Parent subprocess wall clock: per-arm Z3 budget plus overhead so JSON can flush.
SUBPROCESS_OVERHEAD_S_PER_ARM = 2.0
SUBPROCESS_OVERHEAD_S_PAR_OR = 2.0


def available_tactics_list():
    """Return the list of available tactics as a formatted string for LLM guidance."""
    return ", ".join(AVAILABLE_TACTICS)


def get_strategy():
    """Return the portfolio arms. Only the EVOLVE-BLOCK is mutated."""
    # EVOLVE-BLOCK-START
    portfolio_arms = [
        ["simplify", "smt"],
    ]
    # EVOLVE-BLOCK-END
    return {"portfolio_arms": list(portfolio_arms)}


def _validate_arms(cfg: dict) -> list[list[str]]:
    arms = cfg.get("portfolio_arms")
    if not isinstance(arms, list) or not arms:
        raise ValueError("portfolio_arms must be a non-empty list of arms")
    if len(arms) > MAX_ARMS:
        raise ValueError(f"portfolio_arms has {len(arms)} arms; max is {MAX_ARMS}")

    cleaned_arms: list[list[str]] = []
    for i, arm in enumerate(arms):
        if not isinstance(arm, list) or not arm:
            raise ValueError(f"arm {i} must be a non-empty list of tactic names")
        if len(arm) > MAX_TACTICS_PER_ARM:
            raise ValueError(
                f"arm {i} has {len(arm)} tactics; max is {MAX_TACTICS_PER_ARM}"
            )
        cleaned: list[str] = []
        for name in arm:
            if not isinstance(name, str) or name not in _ALLOWED:
                raise ValueError(f"unknown tactic: {name!r}")
            cleaned.append(name)
        cleaned_arms.append(cleaned)
    return cleaned_arms


def _build_then_tactic(ctx, tactic_names: list[str]):
    """Apply tactic names in order with Then."""
    tactics = [z3.Tactic(name, ctx=ctx) for name in tactic_names]
    combined = tactics[0]
    for tactic in tactics[1:]:
        combined = z3.Then(combined, tactic)
    return combined


def _with_fail_if_undecided(ctx, tactic):
    """Wrap tactic so undecided outcomes count as failure (z3alpha Stage-1 style)."""
    return z3.Then(tactic, z3.Tactic("fail-if-undecided", ctx=ctx))


def _build_par_or_tactic(ctx, arms: list[list[str]]):
    """True ParOr of Then-arms, each wrapped with fail-if-undecided."""
    wrapped = [
        _with_fail_if_undecided(ctx, _build_then_tactic(ctx, arm)) for arm in arms
    ]
    if len(wrapped) == 1:
        return wrapped[0]
    return z3.ParOr(*wrapped)


def _run_arm_on_assertions(ctx, assertions, arm: list[str], timeout_ms: int) -> dict:
    """Run one Then-arm alone. Returns result/solved/solve_time/error."""
    arm_start = time.perf_counter()
    out = {
        "arm": list(arm),
        "result": "unknown",
        "solved": False,
        "solve_time": 0.0,
        "error": None,
    }
    try:
        tactic = _build_then_tactic(ctx, arm)
        solver = tactic.solver()
        solver.set(timeout=timeout_ms)
        for assertion in assertions:
            solver.add(assertion)
        result = solver.check()
        out["solve_time"] = time.perf_counter() - arm_start
        if result == z3.sat:
            out["result"] = "sat"
            out["solved"] = True
        elif result == z3.unsat:
            out["result"] = "unsat"
            out["solved"] = True
        else:
            out["result"] = "unknown"
            out["solved"] = False
    except Exception as e:
        out["solve_time"] = time.perf_counter() - arm_start
        out["error"] = str(e)
        out["result"] = "error"
        out["solved"] = False
    return out


def _solve_instance_virtual_union(instance_path, timeout_ms=INSTANCE_TIMEOUT_MS):
    """
    Virtual-union eval: each arm gets a full timeout_ms budget alone.
    Stop after the first arm that solves (sat/unsat).
    """
    stats = {
        "instance": instance_path,
        "timeout_ms": timeout_ms,
        "solve_time": 0.0,
        "result": "unknown",
        "solved": False,
        "error": None,
        "eval_mode": "virtual_union",
        "winning_arm_index": None,
        "arm_results": [],
    }
    start_total = time.perf_counter()

    try:
        with open(instance_path, "r") as f:
            content = f.read()
        arms = _validate_arms(get_strategy())
        ctx = z3.Context()
        assertions = z3.parse_smt2_string(content, ctx=ctx)

        for idx, arm in enumerate(arms):
            arm_out = _run_arm_on_assertions(ctx, assertions, arm, timeout_ms)
            stats["arm_results"].append(arm_out)
            if arm_out["solved"]:
                stats["solved"] = True
                stats["result"] = arm_out["result"]
                stats["winning_arm_index"] = idx
                break
        else:
            if stats["arm_results"] and all(
                a["result"] == "error" for a in stats["arm_results"]
            ):
                stats["result"] = "error"
                stats["error"] = stats["arm_results"][-1].get("error")
            else:
                stats["result"] = "unknown"

    except Exception as e:
        stats["error"] = str(e)
        stats["result"] = "error"
        stats["solved"] = False

    stats["solve_time"] = time.perf_counter() - start_total
    return stats


def _solve_instance_par_or(instance_path, timeout_ms=INSTANCE_TIMEOUT_MS):
    """True z3.ParOr deploy path: one shared wall budget for all arms."""
    stats = {
        "instance": instance_path,
        "timeout_ms": timeout_ms,
        "solve_time": 0.0,
        "result": "unknown",
        "solved": False,
        "error": None,
        "eval_mode": "par_or",
        "winning_arm_index": None,
        "arm_results": [],
    }
    start_total = time.perf_counter()

    try:
        with open(instance_path, "r") as f:
            content = f.read()
        arms = _validate_arms(get_strategy())
        ctx = z3.Context()
        assertions = z3.parse_smt2_string(content, ctx=ctx)
        tactic = _build_par_or_tactic(ctx, arms)
        solver = tactic.solver()
        solver.set(timeout=timeout_ms)
        for assertion in assertions:
            solver.add(assertion)
        result = solver.check()
        stats["solve_time"] = time.perf_counter() - start_total
        if result == z3.sat:
            stats["result"] = "sat"
            stats["solved"] = True
        elif result == z3.unsat:
            stats["result"] = "unsat"
            stats["solved"] = True
        else:
            stats["result"] = "unknown"
            stats["solved"] = False
    except Exception as e:
        stats["error"] = str(e)
        stats["result"] = "error"
        stats["solved"] = False
        stats["solve_time"] = time.perf_counter() - start_total

    return stats


def _solve_instance_internal(
    instance_path, timeout_ms=INSTANCE_TIMEOUT_MS, eval_mode="virtual_union"
):
    if eval_mode == "par_or":
        return _solve_instance_par_or(instance_path, timeout_ms)
    return _solve_instance_virtual_union(instance_path, timeout_ms)


def _subprocess_wall_timeout_s(timeout_ms: int, eval_mode: str) -> float:
    """Virtual union may run up to MAX_ARMS full per-arm budgets; ParOr uses one."""
    if eval_mode == "par_or":
        return timeout_ms / 1000.0 + SUBPROCESS_OVERHEAD_S_PAR_OR
    return (
        (timeout_ms * MAX_ARMS) / 1000.0
        + SUBPROCESS_OVERHEAD_S_PER_ARM * MAX_ARMS
    )


def _synthetic_arm_row(arm: list[str]) -> dict:
    return {
        "arm": list(arm),
        "result": "unknown",
        "solved": False,
        "solve_time": 0.0,
        "error": None,
    }


def _parse_subprocess_stats(stdout_text: str | None) -> dict | None:
    if not stdout_text or not stdout_text.strip():
        return None
    try:
        return json.loads(stdout_text.strip())
    except json.JSONDecodeError:
        return None


def _timeout_fallback_stats(
    instance_path: str,
    timeout_ms: int,
    eval_mode: str,
    wall_elapsed_s: float,
    stdout_text: str | None,
) -> dict:
    """Build stats when the parent subprocess wall clock expires."""
    partial = _parse_subprocess_stats(stdout_text)
    arm_results: list[dict] = []
    winning_arm_index = None
    solved = False
    result = "unknown"
    error = None

    if partial:
        arm_results = list(partial.get("arm_results") or [])
        winning_arm_index = partial.get("winning_arm_index")
        solved = bool(partial.get("solved", False))
        result = partial.get("result", "unknown")
        error = partial.get("error")

    try:
        arms = _validate_arms(get_strategy())
    except Exception:
        arms = []

    if eval_mode == "virtual_union" and arms:
        completed = len(arm_results)
        for arm in arms[completed:]:
            arm_results.append(_synthetic_arm_row(arm))

    if not arm_results and arms:
        arm_results = [_synthetic_arm_row(arm) for arm in arms]

    return {
        "instance": instance_path,
        "timeout_ms": timeout_ms,
        "solve_time": wall_elapsed_s,
        "result": result if arm_results else "unknown",
        "solved": solved,
        "error": error,
        "eval_mode": eval_mode,
        "winning_arm_index": winning_arm_index,
        "arm_results": arm_results,
    }


def solve_instance(
    instance_path,
    timeout_ms=INSTANCE_TIMEOUT_MS,
    eval_mode="virtual_union",
):
    """Solve one instance via subprocess (wall clock sized for eval_mode)."""
    start = time.perf_counter()
    cmd = [
        sys.executable,
        __file__,
        "--_solve_instance",
        "--instance_path",
        instance_path,
        "--timeout_ms",
        str(timeout_ms),
        "--eval_mode",
        eval_mode,
    ]

    env = os.environ.copy()
    strategy_dir = os.path.abspath(os.path.join(os.getcwd(), "examples", "z3_strategy"))
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        strategy_dir
        if not existing_pythonpath
        else strategy_dir + os.pathsep + existing_pythonpath
    )

    wall_s = _subprocess_wall_timeout_s(timeout_ms, eval_mode)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=wall_s,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        return _timeout_fallback_stats(
            instance_path,
            timeout_ms,
            eval_mode,
            time.perf_counter() - start,
            exc.stdout,
        )

    if proc.returncode != 0:
        stderr_text = (proc.stderr or "").strip()
        partial = _parse_subprocess_stats(proc.stdout)
        if partial and partial.get("arm_results"):
            if partial.get("solve_time", 0.0) == 0.0:
                partial["solve_time"] = time.perf_counter() - start
            return partial
        return {
            "instance": instance_path,
            "timeout_ms": timeout_ms,
            "solve_time": time.perf_counter() - start,
            "result": "error",
            "solved": False,
            "error": stderr_text
            or f"Solver subprocess failed with code {proc.returncode}",
            "eval_mode": eval_mode,
            "winning_arm_index": None,
            "arm_results": [],
        }

    stdout_text = (proc.stdout or "").strip()
    stats = _parse_subprocess_stats(stdout_text)
    if stats is None:
        return _timeout_fallback_stats(
            instance_path,
            timeout_ms,
            eval_mode,
            time.perf_counter() - start,
            stdout_text,
        )

    if stats.get("solve_time", 0.0) == 0.0:
        stats["solve_time"] = time.perf_counter() - start
    return stats


def run_experiment(**kwargs):
    """
    Main entry point called by the evaluator (evolution = virtual union).

    Kwargs:
    - instance_path: Path to an SMT-LIB instance to solve
    - timeout_ms: Per-arm timeout in milliseconds (virtual union)
    - eval_mode: "virtual_union" (default) or "par_or"
    """
    instance_path = kwargs.get("instance_path")
    timeout_ms = kwargs.get("timeout_ms", INSTANCE_TIMEOUT_MS)
    eval_mode = kwargs.get("eval_mode", "virtual_union")

    if not instance_path:
        raise ValueError("instance_path must be provided")

    return solve_instance(instance_path, timeout_ms, eval_mode=eval_mode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--_solve_instance", action="store_true")
    parser.add_argument("--instance_path", type=str)
    parser.add_argument("--timeout_ms", type=int, default=INSTANCE_TIMEOUT_MS)
    parser.add_argument(
        "--eval_mode",
        type=str,
        default="virtual_union",
        choices=["virtual_union", "par_or"],
    )
    args, _ = parser.parse_known_args()

    if args._solve_instance and args.instance_path:
        result = _solve_instance_internal(
            args.instance_path, args.timeout_ms, eval_mode=args.eval_mode
        )
        print(json.dumps(result), flush=True)