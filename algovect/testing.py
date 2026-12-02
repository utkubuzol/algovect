"""In-memory fakes for tests (core and API suites). Not used at runtime."""
from datetime import date
from typing import Dict, List

from algovect.broker.alpaca import CAPABILITIES
from algovect.broker.base import AccountState, AssetClass, DailyEquity, OrderRequest, OrderResult, Position


class FakeBroker:
    capabilities = CAPABILITIES

    def __init__(self, equity=100_000.0, last_equity=None, cash=None, prices=None, positions=None):
        self.account = AccountState(equity=equity, cash=equity if cash is None else cash,
                                    buying_power=equity if cash is None else cash,
                                    last_equity=equity if last_equity is None else last_equity)
        self.prices: Dict[str, float] = prices or {}
        self.positions: List[Position] = positions or []
        self.submitted: List[OrderRequest] = []

    def get_account(self): return self.account
    def get_positions(self): return list(self.positions)
    def get_latest_price(self, symbol, asset_class): return self.prices[symbol]
    def is_market_open(self, asset_class): return True
    def cancel_order(self, order_id): pass
    def get_daily_equity(self, day: date): return DailyEquity(day, 100_000, 100_000, 0.0)

    def submit_order(self, order: OrderRequest) -> OrderResult:
        self.submitted.append(order)
        return OrderResult(order_id=f"o{len(self.submitted)}", status="filled", symbol=order.symbol,
                           side=order.side, qty=order.qty, filled_qty=order.qty,
                           filled_avg_price=self.prices[order.symbol])

    def get_order(self, order_id): raise AssertionError("not polled for filled orders")


class ListJournal:
    def __init__(self):
        self.decisions, self.fills, self.errors = [], [], []
    def risk_decision(self, symbol, approved, qty, reasons): self.decisions.append((symbol, approved, qty, reasons))
    def order_fill(self, fill): self.fills.append(fill)
    def error(self, context, message): self.errors.append((context, message))


def pos(symbol, qty, price, asset_class=AssetClass.US_EQUITY):
    return Position(symbol=symbol, qty=qty, avg_entry_price=price, market_value=qty * price,
                    current_price=price, asset_class=asset_class)


class BarsBroker(FakeBroker):
    """FakeBroker with canned closes and a switchable equity session."""

    def __init__(self, closes=None, equity_open=True, **kw):
        super().__init__(**kw)
        self.closes = closes or {}
        self.equity_open = equity_open

    def get_closes(self, symbol, asset_class, limit, timeframe="1Hour"):
        return self.closes[symbol][-limit:]

    def is_market_open(self, asset_class):
        return asset_class is AssetClass.CRYPTO or self.equity_open
