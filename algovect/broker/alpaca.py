"""Alpaca paper adapter: US equities + crypto, paper account only.

Thin translation layer between alpaca-py and `algovect.broker.base`. The
constructor refuses `paper=False`; live trading is outside the launch scope.
Clients can be injected so tests run without network or keys.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, List, Optional
from zoneinfo import ZoneInfo

from algovect.broker.base import (
    AccountState,
    AssetClass,
    BrokerCapabilities,
    DailyEquity,
    OrderRequest,
    OrderResult,
    OrderSide,
    OrderType,
    PaperOnlyError,
    Position,
)

NY = ZoneInfo("America/New_York")

_TIMEFRAMES = {
    "15Min": ("Minute", 15, timedelta(minutes=15)),
    "1Hour": ("Hour", 1, timedelta(hours=1)),
    "1Day": ("Day", 1, timedelta(days=1)),
}

CAPABILITIES = BrokerCapabilities(
    name="alpaca-paper",
    asset_classes=frozenset({AssetClass.US_EQUITY, AssetClass.CRYPTO}),
    order_types=frozenset({OrderType.MARKET, OrderType.LIMIT}),
    paper=True,
    fractional=True,
    trades_24_7=frozenset({AssetClass.CRYPTO}),
)


def _f(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _enum_value(v: Any) -> str:
    return str(getattr(v, "value", v))


def _asset_class(v: Any) -> AssetClass:
    return AssetClass.CRYPTO if _enum_value(v) == "crypto" else AssetClass.US_EQUITY


class AlpacaPaperAdapter:
    capabilities = CAPABILITIES

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        paper: bool = True,
        *,
        trading_client: Any = None,
        stock_data_client: Any = None,
        crypto_data_client: Any = None,
    ) -> None:
        if not paper:
            raise PaperOnlyError("Algovect only trades Alpaca paper accounts at launch")
        if trading_client is None:
            from alpaca.trading.client import TradingClient

            trading_client = TradingClient(api_key, secret_key, paper=True)
        self.trading = trading_client
        self._api_key, self._secret_key = api_key, secret_key
        self._stock_data = stock_data_client
        self._crypto_data = crypto_data_client

    # ------------------------------------------------------------ account
    def get_account(self) -> AccountState:
        a = self.trading.get_account()
        equity = _f(a.equity)
        return AccountState(
            equity=equity,
            cash=_f(a.cash),
            buying_power=_f(a.buying_power),
            last_equity=_f(getattr(a, "last_equity", None), equity),
            currency=str(getattr(a, "currency", "USD") or "USD"),
        )

    def get_positions(self) -> List[Position]:
        out = []
        for p in self.trading.get_all_positions():
            ac = _enum_value(p.asset_class)
            if ac not in ("us_equity", "crypto"):
                continue  # options and others are handled by the legacy options agent
            out.append(Position(
                symbol=p.symbol,
                qty=_f(p.qty),
                avg_entry_price=_f(p.avg_entry_price),
                market_value=_f(p.market_value),
                current_price=_f(p.current_price),
                asset_class=_asset_class(ac),
                unrealized_pl=_f(p.unrealized_pl),
            ))
        return out

    # ------------------------------------------------------------ market data
    def get_latest_price(self, symbol: str, asset_class: AssetClass) -> float:
        if asset_class is AssetClass.CRYPTO:
            from alpaca.data.requests import CryptoLatestTradeRequest

            if self._crypto_data is None:
                from alpaca.data.historical.crypto import CryptoHistoricalDataClient

                self._crypto_data = CryptoHistoricalDataClient(self._api_key, self._secret_key)
            res = self._crypto_data.get_crypto_latest_trade(
                CryptoLatestTradeRequest(symbol_or_symbols=symbol))
        else:
            from alpaca.data.requests import StockLatestTradeRequest

            if self._stock_data is None:
                from alpaca.data.historical.stock import StockHistoricalDataClient

                self._stock_data = StockHistoricalDataClient(self._api_key, self._secret_key)
            res = self._stock_data.get_stock_latest_trade(
                StockLatestTradeRequest(symbol_or_symbols=symbol))
        return _f(res[symbol].price)

    def get_closes(self, symbol: str, asset_class: AssetClass, limit: int,
                   timeframe: str = "1Hour") -> List[float]:
        """Closes of *completed* bars only, oldest first (no look-ahead from a
        bar that is still forming)."""
        from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

        unit, amount, step = _TIMEFRAMES[timeframe]
        tf = TimeFrame(amount, getattr(TimeFrameUnit, unit))
        now = datetime.now(tz=NY)
        # Over-fetch: equities skip nights and weekends.
        span = step * limit * (1 if asset_class is AssetClass.CRYPTO else 4) + timedelta(days=5)
        kwargs = dict(symbol_or_symbols=symbol, timeframe=tf, start=now - span)
        if asset_class is AssetClass.CRYPTO:
            from alpaca.data.requests import CryptoBarsRequest

            if self._crypto_data is None:
                from alpaca.data.historical.crypto import CryptoHistoricalDataClient

                self._crypto_data = CryptoHistoricalDataClient(self._api_key, self._secret_key)
            bars = self._crypto_data.get_crypto_bars(CryptoBarsRequest(**kwargs))
        else:
            from alpaca.data.enums import DataFeed
            from alpaca.data.requests import StockBarsRequest

            if self._stock_data is None:
                from alpaca.data.historical.stock import StockHistoricalDataClient

                self._stock_data = StockHistoricalDataClient(self._api_key, self._secret_key)
            bars = self._stock_data.get_stock_bars(StockBarsRequest(feed=DataFeed.IEX, **kwargs))
        rows = bars.data.get(symbol, []) if hasattr(bars, "data") else bars[symbol]
        done = [b for b in rows if b.timestamp + step <= now]
        return [_f(b.close) for b in done][-limit:]

    def is_market_open(self, asset_class: AssetClass) -> bool:
        if asset_class in self.capabilities.trades_24_7:
            return True
        return bool(self.trading.get_clock().is_open)

    # ------------------------------------------------------------ orders
    def submit_order(self, order: OrderRequest) -> OrderResult:
        from alpaca.trading.enums import OrderSide as ASide
        from alpaca.trading.enums import TimeInForce
        from alpaca.trading.requests import LimitOrderRequest, MarketOrderRequest

        common = dict(
            symbol=order.symbol,
            qty=order.qty,
            side=ASide.BUY if order.side is OrderSide.BUY else ASide.SELL,
            # Crypto has no "day" session on Alpaca: GTC is the documented choice.
            time_in_force=TimeInForce.GTC if order.asset_class is AssetClass.CRYPTO else TimeInForce.DAY,
            client_order_id=order.client_order_id,
        )
        if order.order_type is OrderType.LIMIT:
            req = LimitOrderRequest(limit_price=order.limit_price, **common)
        else:
            req = MarketOrderRequest(**common)
        return self._to_result(self.trading.submit_order(order_data=req))

    def get_order(self, order_id: str) -> OrderResult:
        return self._to_result(self.trading.get_order_by_id(order_id))

    def cancel_order(self, order_id: str) -> None:
        self.trading.cancel_order_by_id(order_id)

    @staticmethod
    def _to_result(o: Any) -> OrderResult:
        avg = getattr(o, "filled_avg_price", None)
        return OrderResult(
            order_id=str(o.id),
            status=_enum_value(o.status),
            symbol=o.symbol,
            side=OrderSide(_enum_value(o.side)),
            qty=_f(o.qty),
            filled_qty=_f(getattr(o, "filled_qty", 0)),
            filled_avg_price=_f(avg) if avg is not None else None,
            submitted_at=getattr(o, "submitted_at", None),
            filled_at=getattr(o, "filled_at", None),
        )

    # ------------------------------------------------------------ reconciliation
    def get_daily_equity(self, day: date) -> DailyEquity:
        """Broker-side P&L for one New York trading day, from portfolio history.

        With timeframe=1D Alpaca returns one point per session; profit_loss
        excludes deposits/withdrawals, which is exactly what reconciliation needs.
        """
        from alpaca.trading.requests import GetPortfolioHistoryRequest

        hist = self.trading.get_portfolio_history(GetPortfolioHistoryRequest(
            period="1W", timeframe="1D", date_end=day + timedelta(days=1)))
        return daily_equity_from_history(hist, day)


def daily_equity_from_history(hist: Any, day: date) -> DailyEquity:
    stamps = list(hist.timestamp or [])
    for i, ts in enumerate(stamps):
        d = datetime.fromtimestamp(int(ts), tz=NY).date()
        if d == day:
            end = _f(hist.equity[i])
            pl = _f(hist.profit_loss[i])
            return DailyEquity(day=day, start_equity=end - pl, end_equity=end, profit_loss=pl,
                               extras={"profit_loss_pct": _f((hist.profit_loss_pct or [None])[i])
                                       if hist.profit_loss_pct else None})
    raise LookupError(f"no portfolio history point for {day.isoformat()}")


def make_adapter(api_key: str, secret_key: str, paper: Optional[bool] = True) -> AlpacaPaperAdapter:
    return AlpacaPaperAdapter(api_key, secret_key, paper=bool(paper))
