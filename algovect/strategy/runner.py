"""One strategy cycle: signal per symbol -> OrderRouter (risk engine inside).

The runner never calls the broker's submit path itself; every order goes
through `OrderRouter.route`, so the risk engine and the journal see it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence

from algovect.broker.base import AssetClass, Broker, OrderRequest, OrderSide, norm_symbol
from algovect.execution.router import OrderRouter
from algovect.strategy.sma import SmaCross


def asset_class_of(symbol: str) -> AssetClass:
    return AssetClass.CRYPTO if "/" in symbol else AssetClass.US_EQUITY


@dataclass
class SignalResult:
    symbol: str
    signal: Optional[str]
    action: str  # "buy" | "sell" | "hold" | "skip"
    detail: str = ""
    approved: Optional[bool] = None
    qty: float = 0.0
    reasons: List[str] = field(default_factory=list)


def run_signal_cycle(broker: Broker, router: Optional[OrderRouter], symbols: Sequence[str],
                     strategy: SmaCross, order_pct: float, timeframe: str = "1Hour",
                     on_signal: Optional[Callable[[SignalResult], None]] = None) -> List[SignalResult]:
    """router=None means scan mode: compute and report signals, place nothing."""
    if not 0 < order_pct <= 1:
        raise ValueError("order_pct must be in (0, 1]")
    out: List[SignalResult] = []
    held = {norm_symbol(p.symbol): p for p in broker.get_positions()}
    equity = broker.get_account().equity

    for sym in symbols:
        ac = asset_class_of(sym)
        if not broker.is_market_open(ac):
            res = SignalResult(sym, None, "skip", "market closed")
        else:
            try:
                closes = broker.get_closes(sym, ac, strategy.lookback + 2, timeframe)
            except Exception as e:  # noqa: BLE001 - one bad symbol must not stop the rest
                res = SignalResult(sym, None, "skip", f"no data: {e}")
            else:
                sig = strategy.signal(closes)
                pos = held.get(norm_symbol(sym))
                has_pos = pos is not None and pos.qty > 0
                if sig is None:
                    res = SignalResult(sym, None, "skip", f"only {len(closes)} bars")
                elif sig == "long" and not has_pos:
                    price = closes[-1]
                    res = SignalResult(sym, sig, "buy", qty=equity * order_pct / price)
                    if router is not None:
                        r = router.route(OrderRequest(sym, OrderSide.BUY, res.qty, ac))
                        res.approved, res.qty, res.reasons = r.decision.approved, r.decision.qty, r.decision.reasons
                elif sig == "flat" and has_pos:
                    res = SignalResult(sym, sig, "sell", qty=pos.qty)
                    if router is not None:
                        r = router.route(OrderRequest(sym, OrderSide.SELL, pos.qty, ac))
                        res.approved, res.qty, res.reasons = r.decision.approved, r.decision.qty, r.decision.reasons
                else:
                    res = SignalResult(sym, sig, "hold")
        out.append(res)
        if on_signal:
            on_signal(res)
    return out
