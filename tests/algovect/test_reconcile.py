from datetime import date

import pytest

from algovect.broker.base import DailyEquity
from algovect.reconcile.daily import journal_day_pnl, reconcile_day
from tests.algovect.fakes import pos

D = date(2026, 12, 2)


def f(sym, side, qty, px, fee=0.0):
    return {"symbol": sym, "side": side, "qty": qty, "price": px, "fee": fee}


def test_journal_pnl_buy_and_mark():
    pnl, q, probs = journal_day_pnl([], [f("AAPL", "buy", 10, 100)], {}, {"AAPL": 105})
    assert pnl == pytest.approx(50) and q == {"AAPL": 10} and probs == []


def test_journal_pnl_carried_position_and_round_trip_with_fees():
    prior = [f("AAPL", "buy", 10, 90)]
    day = [f("AAPL", "sell", 10, 110, fee=1), f("MSFT", "buy", 1, 400), f("MSFT", "sell", 1, 402, fee=0.5)]
    pnl, q, _ = journal_day_pnl(prior, day, {"AAPL": 100}, {})
    # AAPL: 1100 - 1 - 10*100 = 99 ; MSFT: 2 - 0.5 = 1.5
    assert pnl == pytest.approx(100.5) and q == {}


def test_reconcile_ok_within_tolerance():
    r = reconcile_day(D, [], [f("AAPL", "buy", 10, 100)], {}, [pos("AAPL", 10, 105)],
                      DailyEquity(D, 100_000, 100_048, 48.0))
    assert r.ok and r.status == "ok" and r.diff == pytest.approx(2.0)
    assert r.end_marks == {"AAPL": 105} and r.end_qty == {"AAPL": 10}


def test_reconcile_flags_pnl_gap_over_half_percent():
    r = reconcile_day(D, [], [f("AAPL", "buy", 10, 100)], {}, [pos("AAPL", 10, 105)],
                      DailyEquity(D, 100_000, 99_400, -600.0))
    assert not r.ok and r.status == "mismatch" and "tolerance" in r.problems[-1]


def test_reconcile_flags_position_opened_outside_journal():
    r = reconcile_day(D, [], [], {}, [pos("TSLA", 5, 300)], DailyEquity(D, 100_000, 100_000, 0.0))
    assert r.status == "mismatch" and "qty mismatch TSLA" in r.problems[0]


def test_reconcile_incomplete_without_start_mark():
    r = reconcile_day(D, [f("AAPL", "buy", 10, 90)], [], {}, [pos("AAPL", 10, 100)],
                      DailyEquity(D, 100_000, 100_000, 0.0))
    assert r.status == "incomplete" and not r.ok


def test_reconcile_matches_crypto_symbols_and_tolerates_fee_in_coin():
    from algovect.broker.base import AssetClass
    r = reconcile_day(D, [], [f("BTC/USD", "buy", 0.01, 90_000)], {},
                      [pos("BTCUSD", 0.009975, 90_000, AssetClass.CRYPTO)],
                      DailyEquity(D, 100_000, 99_997.75, -2.25))
    assert r.status == "ok", r.problems
