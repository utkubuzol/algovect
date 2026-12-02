import pytest

from algovect.broker.base import AssetClass
from algovect.execution.router import OrderRouter
from algovect.risk.engine import RiskEngine, RiskLimits
from algovect.strategy.runner import run_signal_cycle
from algovect.strategy.sma import SmaCross
from tests.algovect.fakes import BarsBroker, ListJournal, pos

UP = [float(x) for x in range(1, 41)]        # rising: fast > slow -> long
DOWN = [float(x) for x in range(40, 0, -1)]  # falling: fast < slow -> flat


def test_sma_signal():
    s = SmaCross(3, 10)
    assert s.signal(UP) == "long" and s.signal(DOWN) == "flat" and s.signal(UP[:5]) is None
    with pytest.raises(ValueError):
        SmaCross(10, 5)


def test_buys_on_long_through_risk_engine():
    b = BarsBroker(closes={"BTC/USD": [p * 2000 for p in UP]}, prices={"BTC/USD": 80_000.0})
    j = ListJournal()
    r = OrderRouter(b, RiskEngine(RiskLimits(max_position_pct=0.03)), j)
    res = run_signal_cycle(b, r, ["BTC/USD"], SmaCross(3, 10), order_pct=0.10)
    assert res[0].action == "buy" and res[0].approved
    # strategy asked for 10% of equity; risk engine capped it at 3%
    assert b.submitted[0].qty * 80_000 == pytest.approx(3_000, rel=1e-3)
    assert any("position cap" in x for x in res[0].reasons)
    assert j.fills and j.fills[0].symbol == "BTC/USD"


def test_sells_on_flat_when_holding_crypto_position_named_without_slash():
    b = BarsBroker(closes={"BTC/USD": DOWN}, prices={"BTC/USD": 50_000.0},
                   positions=[pos("BTCUSD", 0.02, 50_000.0, AssetClass.CRYPTO)])
    r = OrderRouter(b, RiskEngine(RiskLimits()), ListJournal())
    res = run_signal_cycle(b, r, ["BTC/USD"], SmaCross(3, 10), order_pct=0.03)
    assert res[0].action == "sell" and res[0].approved and b.submitted[0].qty == 0.02


def test_scan_mode_places_nothing_and_equities_skip_when_closed():
    b = BarsBroker(closes={"SPY": UP, "ETH/USD": UP}, prices={"SPY": 40.0, "ETH/USD": 40.0}, equity_open=False)
    seen = []
    res = run_signal_cycle(b, None, ["SPY", "ETH/USD"], SmaCross(3, 10), 0.03, on_signal=seen.append)
    assert [x.action for x in res] == ["skip", "buy"] and b.submitted == [] and len(seen) == 2


def test_hold_when_already_long():
    b = BarsBroker(closes={"SPY": UP}, prices={"SPY": 40.0}, positions=[pos("SPY", 5, 40.0)])
    res = run_signal_cycle(b, None, ["SPY"], SmaCross(3, 10), 0.03)
    assert res[0].action == "hold"
