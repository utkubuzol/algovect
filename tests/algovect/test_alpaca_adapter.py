from datetime import date, datetime
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

import pytest

from algovect.broker.alpaca import AlpacaPaperAdapter, daily_equity_from_history
from algovect.broker.base import AssetClass, OrderRequest, OrderSide, OrderType, PaperOnlyError


class FakeTrading:
    def __init__(self):
        self.orders = []

    def get_account(self):
        return NS(equity="101000.5", cash="50000", buying_power="100000", last_equity="100000", currency="USD")

    def get_all_positions(self):
        return [
            NS(symbol="AAPL", qty="10", avg_entry_price="190", market_value="2000", current_price="200",
               unrealized_pl="100", asset_class=NS(value="us_equity")),
            NS(symbol="BTCUSD", qty="0.01", avg_entry_price="90000", market_value="950", current_price="95000",
               unrealized_pl="50", asset_class=NS(value="crypto")),
            NS(symbol="SPY261218P00500000", qty="-1", avg_entry_price="2", market_value="-150",
               current_price="1.5", unrealized_pl="50", asset_class=NS(value="us_option")),
        ]

    def submit_order(self, order_data):
        self.orders.append(order_data)
        return NS(id="abc", status=NS(value="accepted"), symbol=order_data.symbol,
                  side=NS(value=order_data.side.value), qty=order_data.qty, filled_qty="0", filled_avg_price=None)

    def get_clock(self):
        return NS(is_open=False)


def test_refuses_live_account():
    with pytest.raises(PaperOnlyError):
        AlpacaPaperAdapter("k", "s", paper=False, trading_client=FakeTrading())


def test_account_and_positions_are_normalised_and_options_skipped():
    a = AlpacaPaperAdapter("k", "s", trading_client=FakeTrading())
    acc = a.get_account()
    assert acc.equity == 101000.5 and acc.last_equity == 100000
    ps = a.get_positions()
    assert [p.symbol for p in ps] == ["AAPL", "BTCUSD"]
    assert ps[1].asset_class is AssetClass.CRYPTO


def test_crypto_orders_use_gtc_and_equities_day():
    t = FakeTrading()
    a = AlpacaPaperAdapter("k", "s", trading_client=t)
    a.submit_order(OrderRequest("BTC/USD", OrderSide.BUY, 0.01, AssetClass.CRYPTO))
    a.submit_order(OrderRequest("AAPL", OrderSide.SELL, 1, AssetClass.US_EQUITY,
                                order_type=OrderType.LIMIT, limit_price=201.0))
    assert t.orders[0].time_in_force.value == "gtc"
    assert t.orders[1].time_in_force.value == "day" and t.orders[1].limit_price == 201.0


def test_crypto_market_always_open_equity_uses_clock():
    a = AlpacaPaperAdapter("k", "s", trading_client=FakeTrading())
    assert a.is_market_open(AssetClass.CRYPTO) is True
    assert a.is_market_open(AssetClass.US_EQUITY) is False


def test_daily_equity_from_history_picks_ny_day():
    ny = ZoneInfo("America/New_York")
    ts = [int(datetime(2026, 12, d, 0, 0, tzinfo=ny).timestamp()) for d in (1, 2)]
    hist = NS(timestamp=ts, equity=[100_000.0, 100_500.0], profit_loss=[0.0, 500.0], profit_loss_pct=[0, 0.005])
    de = daily_equity_from_history(hist, date(2026, 12, 2))
    assert de.profit_loss == 500.0 and de.start_equity == 100_000.0
    with pytest.raises(LookupError):
        daily_equity_from_history(hist, date(2026, 12, 3))
