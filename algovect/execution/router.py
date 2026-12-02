"""OrderRouter: the single path from a strategy's order proposal to a broker.

proposal -> RiskEngine.check -> Broker.submit_order -> journal fill.
Nothing else in the codebase may call `Broker.submit_order`; a test enforces it.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional, Protocol

from algovect.broker.base import Broker, OrderRequest, OrderResult
from algovect.risk.engine import RiskDecision, RiskEngine


@dataclass
class Fill:
    """Standard fill record. Reconciliation reads exactly these fields."""

    order_id: str
    symbol: str
    side: str
    qty: float
    price: float
    asset_class: str
    ts: str
    fee: float = 0.0
    expected_price: Optional[float] = None
    broker: str = ""

    def to_payload(self) -> dict:
        return asdict(self)


class JournalSink(Protocol):
    def risk_decision(self, symbol: str, approved: bool, qty: float, reasons: list) -> None: ...

    def order_fill(self, fill: Fill) -> None: ...

    def error(self, context: str, message: str) -> None: ...


@dataclass
class RoutedOrder:
    decision: RiskDecision
    result: Optional[OrderResult] = None
    fill: Optional[Fill] = None


class OrderRouter:
    def __init__(self, broker: Broker, risk: RiskEngine, journal: JournalSink,
                 poll_seconds: float = 1.0, poll_timeout: float = 30.0) -> None:
        if not broker.capabilities.paper:
            raise RuntimeError("live brokers are not allowed at launch")
        self.broker, self.risk, self.journal = broker, risk, journal
        self.poll_seconds, self.poll_timeout = poll_seconds, poll_timeout

    def route(self, order: OrderRequest) -> RoutedOrder:
        if order.asset_class not in self.broker.capabilities.asset_classes:
            raise ValueError(f"{self.broker.capabilities.name} cannot trade {order.asset_class.value}")

        account = self.broker.get_account()
        positions = self.broker.get_positions()
        price = order.reference_price or self.broker.get_latest_price(order.symbol, order.asset_class)
        decision = self.risk.check(order, account, positions, price)
        self.journal.risk_decision(order.symbol, decision.approved, decision.qty, decision.reasons)
        if not decision.approved:
            return RoutedOrder(decision)

        sized = OrderRequest(
            symbol=order.symbol, side=order.side, qty=decision.qty, asset_class=order.asset_class,
            order_type=order.order_type, limit_price=order.limit_price,
            client_order_id=order.client_order_id or f"av-{uuid.uuid4().hex[:20]}",
            reference_price=price,
        )
        try:
            result = self.broker.submit_order(sized)
            result = self._wait(result)
        except Exception as e:  # noqa: BLE001 - journal and surface
            self.journal.error("submit_order", f"{order.symbol}: {e}")
            raise

        fill = None
        if result.filled_qty > 0 and result.filled_avg_price:
            fill = Fill(
                order_id=result.order_id, symbol=result.symbol, side=result.side.value,
                qty=result.filled_qty, price=result.filled_avg_price,
                asset_class=order.asset_class.value, fee=result.fee, expected_price=price,
                ts=(result.filled_at or datetime.now(timezone.utc)).isoformat(),
                broker=self.broker.capabilities.name,
            )
            self.journal.order_fill(fill)
        return RoutedOrder(decision, result, fill)

    def _wait(self, result: OrderResult) -> OrderResult:
        deadline = time.monotonic() + self.poll_timeout
        terminal = {"filled", "canceled", "expired", "rejected", "done_for_day"}
        while result.status not in terminal and time.monotonic() < deadline:
            time.sleep(self.poll_seconds)
            result = self.broker.get_order(result.order_id)
        return result
