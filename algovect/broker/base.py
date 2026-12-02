"""Broker interface shared by every adapter.

Risk engine, journal and reconciliation only ever see these dataclasses, never
a vendor SDK's wire models. Each adapter declares what it supports through
`BrokerCapabilities`, so new venues (OKX demo, later others) plug in without
touching the risk or journal code.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import FrozenSet, List, Optional, Protocol, runtime_checkable


def norm_symbol(symbol: str) -> str:
    """Alpaca names crypto 'BTC/USD' on orders but 'BTCUSD' on positions."""
    return symbol.replace("/", "").upper()


class PaperOnlyError(RuntimeError):
    """Raised when something tries to build an adapter against a live account."""


class AssetClass(str, Enum):
    US_EQUITY = "us_equity"
    CRYPTO = "crypto"


class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"


@dataclass(frozen=True)
class BrokerCapabilities:
    name: str
    asset_classes: FrozenSet[AssetClass]
    order_types: FrozenSet[OrderType]
    paper: bool
    fractional: bool = False
    trades_24_7: FrozenSet[AssetClass] = frozenset()


@dataclass
class OrderRequest:
    symbol: str
    side: OrderSide
    qty: float
    asset_class: AssetClass
    order_type: OrderType = OrderType.MARKET
    limit_price: Optional[float] = None
    client_order_id: Optional[str] = None
    # Price the strategy expected when it decided to trade. Used for sizing in
    # the risk engine and for expected-vs-realized slippage in the journal.
    reference_price: Optional[float] = None

    def __post_init__(self) -> None:
        if self.qty <= 0:
            raise ValueError("qty must be positive")
        if self.order_type is OrderType.LIMIT and not self.limit_price:
            raise ValueError("limit orders need limit_price")


@dataclass
class OrderResult:
    order_id: str
    status: str
    symbol: str
    side: OrderSide
    qty: float
    filled_qty: float = 0.0
    filled_avg_price: Optional[float] = None
    submitted_at: Optional[datetime] = None
    filled_at: Optional[datetime] = None
    fee: float = 0.0

    @property
    def is_filled(self) -> bool:
        return self.status == "filled"


@dataclass
class AccountState:
    equity: float
    cash: float
    buying_power: float
    # Equity at the previous session close. Alpaca exposes it as last_equity;
    # the daily-loss limit measures against it.
    last_equity: float
    currency: str = "USD"


@dataclass
class Position:
    symbol: str
    qty: float
    avg_entry_price: float
    market_value: float
    current_price: float
    asset_class: AssetClass
    unrealized_pl: float = 0.0


@dataclass
class DailyEquity:
    """Broker's own view of one day: equity at the start and end, and P&L."""

    day: date
    start_equity: float
    end_equity: float
    profit_loss: float
    extras: dict = field(default_factory=dict)


@runtime_checkable
class Broker(Protocol):
    capabilities: BrokerCapabilities

    def get_account(self) -> AccountState: ...

    def get_positions(self) -> List[Position]: ...

    def get_latest_price(self, symbol: str, asset_class: AssetClass) -> float: ...

    def get_closes(self, symbol: str, asset_class: AssetClass, limit: int,
                   timeframe: str = "1Hour") -> List[float]: ...

    def submit_order(self, order: OrderRequest) -> OrderResult: ...

    def get_order(self, order_id: str) -> OrderResult: ...

    def cancel_order(self, order_id: str) -> None: ...

    def is_market_open(self, asset_class: AssetClass) -> bool: ...

    def get_daily_equity(self, day: date) -> DailyEquity: ...
