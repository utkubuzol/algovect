"""Moving-average crossover: long while the fast SMA is above the slow SMA.

Deliberately simple. It exists to exercise the full paper path (signal ->
risk -> broker -> journal -> reconciliation), not to promise an edge.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence


def sma(values: Sequence[float], n: int) -> float:
    if n <= 0 or len(values) < n:
        raise ValueError("not enough values")
    return sum(values[-n:]) / n


@dataclass(frozen=True)
class SmaCross:
    fast: int = 10
    slow: int = 30

    def __post_init__(self) -> None:
        if not 1 <= self.fast < self.slow:
            raise ValueError("need 1 <= fast < slow")

    @property
    def lookback(self) -> int:
        return self.slow

    def signal(self, closes: Sequence[float]) -> Optional[str]:
        """'long', 'flat', or None when there is not enough history."""
        if len(closes) < self.slow:
            return None
        return "long" if sma(closes, self.fast) > sma(closes, self.slow) else "flat"
