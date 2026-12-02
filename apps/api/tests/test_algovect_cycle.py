"""sma_cross strategies run through the algovect engine, not the options agent."""
import app.algovect_cycle as ac
import app.cycle as cycle_mod
import app.risk_store as rs
import pytest
from app.schemas import StrategyIn
from tests.test_risk_and_reconcile import UID, MemSync


@pytest.fixture
def mem(monkeypatch):
    m = MemSync()
    m.tables.update({"runs": [], "strategies": []})

    def update(table, patch, *, eq):
        for r in m.tables.get(table, []):
            if all(str(r.get(k)) == str(v) for k, v in eq.items()):
                r.update(patch)
        return patch

    def insert(table, row, *, returning=True):
        row = {**row, "id": f"{table}-{len(m.tables.setdefault(table, [])) + 1}"}
        m.tables[table].append(row)
        return row

    for mod in (rs.supa_sync, ac.supa_sync, cycle_mod.supa_sync):
        monkeypatch.setattr(mod, "select", m.select)
        monkeypatch.setattr(mod, "insert", insert)
        monkeypatch.setattr(mod, "upsert", m.upsert)
        monkeypatch.setattr(mod, "update", update)
    import app.db_journal as dj
    monkeypatch.setattr(dj.supa_sync, "insert", insert)
    return m


def _broker_factory(closes, prices):
    from algovect.testing import BarsBroker

    def make(*a, **k):
        return BarsBroker(closes=closes, prices=prices)
    return make


UP = [float(x) for x in range(1, 41)]


class NoNotify:
    def notify(self, *a, **k):
        return []


def test_schema_accepts_sma_cross_and_rejects_mixing():
    s = StrategyIn(name="btc", universe=["btc/usd"], strategy_types=["sma_cross"],
                   params={"sma_fast": 5, "sma_slow": 20, "order_pct": 0.03, "timeframe": "1Hour"})
    assert s.universe == ["BTC/USD"] and s.to_row()["params"]["sma_fast"] == 5
    with pytest.raises(ValueError):
        StrategyIn(name="x", strategy_types=["sma_cross", "csp"])
    with pytest.raises(ValueError):
        StrategyIn(name="x", strategy_types=["sma_cross"], params={"timeframe": "2Hour"})


def test_trade_mode_routes_through_risk_engine_and_journals(mem, monkeypatch):
    monkeypatch.setattr(ac, "Notifier", NoNotify)
    import app.db_journal as dj
    monkeypatch.setattr(dj, "Notifier", NoNotify)
    strat = {"id": "s1", "universe": ["BTC/USD"], "strategy_types": ["sma_cross"],
             "params": {"sma_fast": 3, "sma_slow": 10, "order_pct": 0.10}}
    out = ac.run_algovect_cycle(UID, strat, {"api_key": "k", "secret_key": "s"}, "trade",
                                broker_factory=_broker_factory({"BTC/USD": UP}, {"BTC/USD": 40.0}))
    assert out["status"] == "ok" and out["summary"]["actions"]["buy"] == 1
    kinds = [e["kind"] for e in mem.tables["trade_events"]]
    assert kinds == ["order_risk", "order_fill", "signal"]
    fill = mem.tables["trade_events"][1]["payload"]
    assert fill["qty"] * 40.0 == pytest.approx(3_000, rel=1e-3)  # capped at 3% by the risk engine


def test_scan_mode_places_no_orders(mem, monkeypatch):
    import app.db_journal as dj
    monkeypatch.setattr(dj, "Notifier", NoNotify)
    strat = {"id": "s1", "universe": ["BTC/USD"], "strategy_types": ["sma_cross"], "params": {"sma_fast": 3, "sma_slow": 10}}
    ac.run_algovect_cycle(UID, strat, {"api_key": "k", "secret_key": "s"}, "scan",
                          broker_factory=_broker_factory({"BTC/USD": UP}, {"BTC/USD": 40.0}))
    assert [e["kind"] for e in mem.tables["trade_events"]] == ["signal"]


def test_cycle_dispatches_sma_cross(monkeypatch):
    called = {}
    monkeypatch.setattr(ac, "run_algovect_cycle", lambda *a, **k: called.setdefault("yes", True))
    cycle_mod.run_strategy_cycle(UID, {"strategy_types": ["sma_cross"]}, {}, "scan")
    assert called == {"yes": True}
