"""Solver-eval budget counter (cache misses only)."""

from __future__ import annotations

import sys
import warnings


class BudgetExceededError(RuntimeError):
    """Raised when --max-solver-evals is exceeded."""

    def __init__(self, limit: int, consumed: int):
        super().__init__(
            f"Solver eval budget exceeded: limit={limit}, consumed={consumed}"
        )
        self.limit = limit
        self.consumed = consumed


class BudgetCounter:
    """Counts cache misses (actual Z3 subprocess arm evaluations)."""

    def __init__(self, max_evals: int | None = None):
        self.max_evals = max_evals
        self.count = 0
        self._warned_soft = False

    def record_miss(self) -> None:
        """Call immediately before running Z3 on a cache miss."""
        if self.max_evals is None:
            self.count += 1
            return

        if self.count >= self.max_evals:
            raise BudgetExceededError(self.max_evals, self.count)

        threshold = int(0.9 * self.max_evals)
        if not self._warned_soft and threshold > 0 and self.count >= threshold:
            self._warned_soft = True
            msg = (
                f"Approaching --max-solver-evals: {self.count}/{self.max_evals} "
                "(90% soft warning)"
            )
            warnings.warn(msg, stacklevel=3)
            print(msg, file=sys.stderr)

        self.count += 1
        if self.count >= self.max_evals:
            warnings.warn(
                f"Reached --max-solver-evals limit {self.max_evals}",
                stacklevel=3,
            )