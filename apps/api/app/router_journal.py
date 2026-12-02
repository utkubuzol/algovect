"""JournalSink for algovect.execution.OrderRouter, backed by `trade_events`.

Kinds written: `order_risk` (every risk decision) and `order_fill` (standard
fill records that daily reconciliation reads back).
"""
from __future__ import annotations

from typing import Optional

from algovect.execution.router import Fill
from app.db_journal import DBJournal

FILL_KIND = "order_fill"


class RouterJournal:
    def __init__(self, user_id: str, run_id: Optional[str] = None, db: Optional[DBJournal] = None):
        self._db = db or DBJournal(user_id=user_id, run_id=run_id,
                                   notify_kinds=(FILL_KIND, "error"))

    def risk_decision(self, symbol: str, approved: bool, qty: float, reasons: list) -> None:
        self._db._write("order_risk", {"symbol": symbol, "approved": approved, "qty": qty,
                                       "reasons": reasons}, underlying=symbol)

    def order_fill(self, fill: Fill) -> None:
        self._db._write(FILL_KIND, fill.to_payload(), underlying=fill.symbol)

    def error(self, context: str, message: str) -> None:
        self._db.error(context, message)
