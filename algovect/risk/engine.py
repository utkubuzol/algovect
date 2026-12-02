"""Deterministic risk engine: the only layer allowed to say no.

Ported from freedom-agents (pipeline sizing caps, daily-loss kill switch,
manual kill switch) and generalised from options contracts to stock/crypto
quantities. No LLM is consulted here, and the engine never loosens a limit on
its own. Checks run in this order:

1. kill switch (manual or tripped earlier)  -> reject everything that adds risk
2. daily loss vs previous close             -> trip the kill switch, reject
3. per-position size cap                    -> shrink qty
4. total exposure cap                       -> shrink qty
5. open position count                       -> reject new symbols
6. cash / buying power                      -> shrink qty

Sells that reduce an existing long are always allowed, even with the kill
switch on: the switch stops new risk, it must never trap a position.
"""
from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from algovect.broker.base import AccountState, AssetClass, OrderRequest, OrderSide, Position, norm_symbol


@dataclass(frozen=True)
class RiskLimits:
    # Fractions of account equity. Defaults mirror freedom-agents' tested values.
    max_position_pct: float = 0.03          # MAX_TRADE_PCT
    max_exposure_pct: float = 0.40          # MAX_EXPOSURE_PCT
    max_daily_loss_pct: float = 0.05        # DAILY_LOSS_LIMIT_PCT
    max_open_positions: int = 10
    allow_short: bool = False

    def __post_init__(self) -> None:
        for name in ("max_position_pct", "max_exposure_pct", "max_daily_loss_pct"):
            v = getattr(self, name)
            if not 0 < v <= 1:
                raise ValueError(f"{name} must be in (0, 1], got {v}")
        if self.max_open_positions < 1:
            raise ValueError("max_open_positions must be >= 1")

    @classmethod
    def from_dict(cls, d: Optional[Dict]) -> "RiskLimits":
        d = d or {}
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        return cls(**known)


class KillSwitch:
    """In-memory switch with a reason. Persist it via `on_change` (e.g. Supabase)."""

    def __init__(self, engaged: bool = False, reason: str = "", on_change=None) -> None:
        self._lock = threading.Lock()
        self.engaged = engaged
        self.reason = reason
        self._on_change = on_change

    def engage(self, reason: str) -> None:
        with self._lock:
            changed = not self.engaged
            self.engaged, self.reason = True, reason
        if changed and self._on_change:
            self._on_change(True, reason)

    def release(self) -> None:
        """Only a human calls this (API endpoint); the engine never does."""
        with self._lock:
            changed = self.engaged
            self.engaged, self.reason = False, ""
        if changed and self._on_change:
            self._on_change(False, "")


@dataclass
class RiskDecision:
    approved: bool
    qty: float
    reasons: List[str] = field(default_factory=list)
    kill_switch_tripped: bool = False


def _round_qty(qty: float, asset_class: AssetClass) -> float:
    if asset_class is AssetClass.CRYPTO:
        return math.floor(qty * 1e6) / 1e6
    return float(math.floor(qty + 1e-9))  # whole shares at launch


class RiskEngine:
    def __init__(self, limits: RiskLimits, kill_switch: Optional[KillSwitch] = None) -> None:
        self.limits = limits
        self.kill_switch = kill_switch or KillSwitch()

    def daily_loss_pct(self, account: AccountState) -> float:
        if account.last_equity <= 0:
            return 0.0
        return max(0.0, (account.last_equity - account.equity) / account.last_equity)

    def check(self, order: OrderRequest, account: AccountState, positions: List[Position],
              price: float) -> RiskDecision:
        if price <= 0:
            return RiskDecision(False, 0.0, ["no valid price; refusing to size"])

        held = {norm_symbol(p.symbol): p for p in positions}
        current = held.get(norm_symbol(order.symbol))
        reducing = (order.side is OrderSide.SELL and current is not None and current.qty > 0)

        if reducing:
            qty = min(order.qty, current.qty)
            return RiskDecision(True, qty, [] if qty == order.qty else
                                [f"sell trimmed to held qty {current.qty}"])

        if order.side is OrderSide.SELL and not self.limits.allow_short:
            return RiskDecision(False, 0.0, ["short selling is disabled"])

        if self.kill_switch.engaged:
            return RiskDecision(False, 0.0, [f"kill switch engaged: {self.kill_switch.reason}"])

        loss = self.daily_loss_pct(account)
        if loss >= self.limits.max_daily_loss_pct:
            reason = (f"daily loss {loss:.2%} >= limit {self.limits.max_daily_loss_pct:.2%}")
            self.kill_switch.engage(reason)
            return RiskDecision(False, 0.0, [reason], kill_switch_tripped=True)

        reasons: List[str] = []
        equity = account.equity
        qty = order.qty

        cur_value = abs(current.market_value) if current else 0.0
        pos_room = equity * self.limits.max_position_pct - cur_value
        if pos_room <= 0:
            return RiskDecision(False, 0.0, [f"{order.symbol} already at position cap"])
        if qty * price > pos_room:
            qty = pos_room / price
            reasons.append(f"sized down to position cap {self.limits.max_position_pct:.0%} of equity")

        exposure = sum(abs(p.market_value) for p in positions)
        exp_room = equity * self.limits.max_exposure_pct - exposure
        if exp_room <= 0:
            return RiskDecision(False, 0.0, reasons + ["portfolio exposure cap reached"])
        if qty * price > exp_room:
            qty = exp_room / price
            reasons.append(f"sized down to exposure cap {self.limits.max_exposure_pct:.0%} of equity")

        if current is None and len(positions) >= self.limits.max_open_positions:
            return RiskDecision(False, 0.0, reasons + [
                f"max open positions reached ({len(positions)}/{self.limits.max_open_positions})"])

        bp = min(account.buying_power, account.cash) if account.cash > 0 else account.buying_power
        if qty * price > bp:
            qty = bp / price
            reasons.append("sized down to available cash")

        qty = _round_qty(min(qty, order.qty), order.asset_class)
        if qty <= 0:
            return RiskDecision(False, 0.0, reasons + ["size rounds to zero"])
        return RiskDecision(True, qty, reasons)
