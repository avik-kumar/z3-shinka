"""Per-arm Z3 evaluation cache for virtual-union portfolio scoring."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

import z3

from budget import BudgetCounter, BudgetExceededError
from run_config import ARM_CACHE_DIR, LOGIC


EvalFn = Callable[[list[str], str], dict[str, Any]]


def normalize_tactic_chain(chain: list[str]) -> list[str]:
    """Normalize a tactic chain for stable cache keys."""
    if not isinstance(chain, list) or not chain:
        raise ValueError("tactic_chain must be a non-empty list of strings")
    out: list[str] = []
    for name in chain:
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"invalid tactic name in chain: {name!r}")
        out.append(name.strip())
    return out


def z3_version_string() -> str:
    """Z3 version string for cache namespacing."""
    try:
        major, minor, build, _ = z3.get_version()
        return f"{major}.{minor}.{build}"
    except Exception:
        return z3.get_version_string()


def chain_digest(tactic_chain: list[str]) -> str:
    normalized = normalize_tactic_chain(tactic_chain)
    raw = json.dumps(normalized, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def instance_id_for_path(instance_path: str | Path) -> str:
    return Path(instance_path).name


class ArmCache:
    """
    File-backed cache keyed by (dataset_hash, z3_version, timeout_ms, tactic_chain).

    Each chain stores instances.json mapping instance_id -> arm row.
    """

    def __init__(
        self,
        *,
        dataset_hash: str,
        timeout_ms: int,
        cache_dir: Path | None = None,
        logic: str = LOGIC,
        z3_version: str | None = None,
    ):
        self.dataset_hash = dataset_hash
        self.timeout_ms = timeout_ms
        self.logic = logic
        self.z3_version = z3_version or z3_version_string()
        self.cache_dir = cache_dir or ARM_CACHE_DIR
        self.hits = 0
        self.misses = 0

    def _chain_dir(self, tactic_chain: list[str]) -> Path:
        digest = chain_digest(tactic_chain)
        return (
            Path(self.cache_dir)
            / self.logic
            / self.dataset_hash
            / self.z3_version
            / str(self.timeout_ms)
            / digest
        )

    def _instances_path(self, tactic_chain: list[str]) -> Path:
        return self._chain_dir(tactic_chain) / "instances.json"

    def _load_store(self, tactic_chain: list[str]) -> dict[str, Any]:
        path = self._instances_path(tactic_chain)
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
        if not isinstance(data, dict):
            return {}
        return data

    def _save_store(self, tactic_chain: list[str], store: dict[str, Any]) -> None:
        path = self._instances_path(tactic_chain)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(store, indent=2) + "\n", encoding="utf-8")

    def get_or_eval_arm(
        self,
        tactic_chain: list[str],
        instance_path: str,
        eval_fn: EvalFn,
        budget: BudgetCounter | None = None,
    ) -> dict[str, Any]:
        """Return cached arm row or evaluate via eval_fn on miss."""
        chain = normalize_tactic_chain(tactic_chain)
        inst_id = instance_id_for_path(instance_path)
        store = self._load_store(chain)
        cached = store.get(inst_id)
        if isinstance(cached, dict) and cached.get("instance_id") == inst_id:
            self.hits += 1
            row = dict(cached)
            row.setdefault("arm", list(chain))
            row["cache_hit"] = True
            return row

        if budget is not None:
            budget.record_miss()
        self.misses += 1

        row = eval_fn(chain, instance_path)
        row = dict(row)
        row["instance_id"] = inst_id
        row.setdefault("arm", list(chain))
        row["cache_hit"] = False
        store[inst_id] = {
            "instance_id": inst_id,
            "status": row.get("result"),
            "result": row.get("result"),
            "solved": row.get("solved", False),
            "solve_time": row.get("solve_time", 0.0),
            "error": row.get("error"),
            "arm": list(chain),
        }
        self._save_store(chain, store)
        return row


def compose_virtual_union(
    arms: list[list[str]],
    instances: list[str],
    cache: ArmCache,
    eval_fn: EvalFn,
    budget: BudgetCounter | None = None,
) -> list[dict[str, Any]]:
    """
  Virtual-union portfolio eval with per-arm cache.

    For each instance, walk arms in order; stop at first solve; only Z3 on miss.
    """
    results: list[dict[str, Any]] = []
    try:
        for instance_path in instances:
            results.append(
                _compose_one_instance(arms, instance_path, cache, eval_fn, budget)
            )
    except BudgetExceededError:
        return results
    return results


def _compose_one_instance(
    arms: list[list[str]],
    instance_path: str,
    cache: ArmCache,
    eval_fn: EvalFn,
    budget: BudgetCounter | None,
) -> dict[str, Any]:
    import time

    start_total = time.perf_counter()
    stats: dict[str, Any] = {
        "instance": instance_path,
        "timeout_ms": cache.timeout_ms,
        "solve_time": 0.0,
        "result": "unknown",
        "solved": False,
        "error": None,
        "eval_mode": "virtual_union",
        "winning_arm_index": None,
        "arm_results": [],
    }
    try:
        for idx, arm in enumerate(arms):
            arm_out = cache.get_or_eval_arm(arm, instance_path, eval_fn, budget=budget)
            stats["arm_results"].append(arm_out)
            if arm_out.get("solved"):
                stats["solved"] = True
                stats["result"] = arm_out.get("result")
                stats["winning_arm_index"] = idx
                break
        else:
            if stats["arm_results"] and all(
                a.get("result") == "error" for a in stats["arm_results"]
            ):
                stats["result"] = "error"
                stats["error"] = stats["arm_results"][-1].get("error")
            else:
                stats["result"] = "unknown"
    except BudgetExceededError:
        stats["solve_time"] = time.perf_counter() - start_total
        raise
    stats["solve_time"] = time.perf_counter() - start_total
    return stats