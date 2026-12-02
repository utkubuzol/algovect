import pytest

from algovect.broker.base import AccountState, AssetClass, OrderRequest, OrderSide
from algovect.risk.engine import KillSwitch, RiskEngine, RiskLimits
from tests.algovect.fakes import pos


def acct(equity=100_000.0, last=None, cash=None):
    return AccountState(equity=equity, cash=equity if cash is None else cash,
                        buying_power=equity if cash is None else cash,
                        last_equity=equity if last is None else last)


def buy(sym="AAPL", qty=100, ac=AssetClass.US_EQUITY):
    return OrderRequest(symbol=sym, side=OrderSide.BUY, qty=qty, asset_class=ac)


def test_position_cap_sizes_down_to_whole_shares():
    eng = RiskEngine(RiskLimits(max_position_pct=0.03))
    d = eng.check(buy(qty=100), acct(), [], price=200.0)  # cap $3,000 -> 15 shares
    assert d.approved and d.qty == 15
    assert any("position cap" in r for r in d.reasons)


def test_crypto_allows_fractional_qty():
    eng = RiskEngine(RiskLimits(max_position_pct=0.03))
    d = eng.check(buy("BTC/USD", 1, AssetClass.CRYPTO), acct(), [], price=90_000.0)
    assert d.approved and d.qty == pytest.approx(0.033333, abs=1e-6)


def test_exposure_cap_blocks_when_full():
    eng = RiskEngine(RiskLimits(max_position_pct=0.5, max_exposure_pct=0.40))
    held = [pos("MSFT", 100, 400.0)]  # $40k = 40%
    d = eng.check(buy("AAPL", 10), acct(), held, price=200.0)
    assert not d.approved and "exposure cap" in d.reasons[-1]


def test_daily_loss_trips_kill_switch_and_blocks_next_orders():
    events = []
    ks = KillSwitch(on_change=lambda on, why: events.append((on, why)))
    eng = RiskEngine(RiskLimits(max_daily_loss_pct=0.05), ks)
    d = eng.check(buy(), acct(equity=94_000, last=100_000), [], price=100.0)
    assert not d.approved and d.kill_switch_tripped and ks.engaged
    assert events and events[0][0] is True
    # Even after equity recovers the switch stays on until a human releases it.
    d2 = eng.check(buy(), acct(), [], price=100.0)
    assert not d2.approved and "kill switch" in d2.reasons[0]
    ks.release()
    assert eng.check(buy(qty=1), acct(), [], price=100.0).approved


def test_kill_switch_never_blocks_closing_a_long():
    ks = KillSwitch(engaged=True, reason="manual")
    eng = RiskEngine(RiskLimits(), ks)
    sell = OrderRequest(symbol="AAPL", side=OrderSide.SELL, qty=50, asset_class=AssetClass.US_EQUITY)
    d = eng.check(sell, acct(), [pos("AAPL", 20, 200.0)], price=200.0)
    assert d.approved and d.qty == 20


def test_short_selling_disabled_by_default():
    eng = RiskEngine(RiskLimits())
    sell = OrderRequest(symbol="AAPL", side=OrderSide.SELL, qty=1, asset_class=AssetClass.US_EQUITY)
    assert not eng.check(sell, acct(), [], price=200.0).approved


def test_max_open_positions():
    eng = RiskEngine(RiskLimits(max_open_positions=1, max_position_pct=0.5, max_exposure_pct=1.0))
    d = eng.check(buy("AAPL", 1), acct(), [pos("MSFT", 1, 10.0)], price=100.0)
    assert not d.approved and "max open positions" in d.reasons[-1]


def test_cash_limits_size():
    eng = RiskEngine(RiskLimits(max_position_pct=1.0, max_exposure_pct=1.0))
    d = eng.check(buy(qty=100), acct(cash=1_000), [], price=300.0)
    assert d.approved and d.qty == 3


def test_invalid_price_rejected():
    assert not RiskEngine(RiskLimits()).check(buy(), acct(), [], price=0).approved


@pytest.mark.parametrize("bad", [{"max_position_pct": 0}, {"max_exposure_pct": 1.5}, {"max_open_positions": 0}])
def test_limits_validate(bad):
    with pytest.raises(ValueError):
        RiskLimits(**bad)


def test_limits_from_dict_ignores_unknown_keys():
    assert RiskLimits.from_dict({"max_position_pct": 0.02, "junk": 1}).max_position_pct == 0.02
