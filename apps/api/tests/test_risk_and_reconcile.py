"""Risk endpoints, kill-switch persistence, and the daily reconciliation job."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import app.reconcile_job as rj
import app.risk_store as rs
import pytest
from app.supa_sync import upsert  # noqa: F401  (import check)
from tests.conftest import TEST_USER

from algovect.broker.base import AssetClass, DailyEquity, OrderRequest, OrderSide, Position

UID = TEST_USER["id"]


class MemSync:
    """In-memory stand-in for app.supa_sync (select/insert/upsert)."""

    def __init__(self):
        self.tables = {"risk_settings": [], "reconciliations": [], "trade_events": [],
                       "broker_credentials": [{"user_id": UID}]}

    def select(self, table, *, columns="*", eq=None, order=None, limit=None, single=False, lt=None, gte=None):
        rows = [r for r in self.tables.get(table, [])
                if all(str(r.get(k)) == str(v) for k, v in (eq or {}).items())
                and all(str(r.get(k)) < str(v) for k, v in (lt or {}).items())
                and all(str(r.get(k)) >= str(v) for k, v in (gte or {}).items())]
        if order and order.endswith(".desc"):
            rows = sorted(rows, key=lambda r: str(r.get(order.split(".")[0])), reverse=True)
        if single:
            return rows[0] if rows else None
        return rows[:limit] if limit else rows

    def insert(self, table, row, *, returning=True):
        self.tables.setdefault(table, []).append(row)
        return row

    def upsert(self, table, row, *, on_conflict):
        keys = on_conflict.split(",")
        rows = self.tables.setdefault(table, [])
        for r in rows:
            if all(r.get(k) == row.get(k) for k in keys):
                r.update(row)
                return r
        rows.append(dict(row))
        return row


@pytest.fixture
def mem(monkeypatch):
    m = MemSync()
    for mod in (rs.supa_sync, rj.supa_sync):
        monkeypatch.setattr(mod, "select", m.select)
        monkeypatch.setattr(mod, "insert", m.insert)
        monkeypatch.setattr(mod, "upsert", m.upsert)
    return m


def test_kill_switch_endpoint_persists_and_engine_sees_it(client, mem):
    assert client.get("/api/risk").json()["kill_switch"] is False
    r = client.post("/api/risk/kill-switch", json={"on": True, "reason": "test"})
    assert r.status_code == 200
    eng = rs.engine_for(UID)
    assert eng.kill_switch.engaged and eng.kill_switch.reason == "test"
    client.post("/api/risk/kill-switch", json={"on": False})
    assert rs.engine_for(UID).kill_switch.engaged is False


def test_limits_endpoint_validates(client, mem):
    assert client.put("/api/risk/limits", json={"max_position_pct": 2}).status_code == 422
    r = client.put("/api/risk/limits", json={"max_position_pct": 0.02})
    assert r.status_code == 200 and r.json()["limits"]["max_position_pct"] == 0.02
    assert rs.engine_for(UID).limits.max_position_pct == 0.02


def test_auto_trip_is_persisted(mem):
    from algovect.broker.base import AccountState
    eng = rs.engine_for(UID)
    acct = AccountState(equity=90_000, cash=90_000, buying_power=90_000, last_equity=100_000)
    d = eng.check(OrderRequest("AAPL", OrderSide.BUY, 1, AssetClass.US_EQUITY), acct, [], 100.0)
    assert d.kill_switch_tripped
    assert mem.tables["risk_settings"][0]["kill_switch"] is True


class FakeAdapter:
    def __init__(self, *a, **k):
        pass

    def get_positions(self):
        return [Position("AAPL", 10, 100, 1050, 105, AssetClass.US_EQUITY)]

    def get_daily_equity(self, day):
        return DailyEquity(day, 100_000, 100_050, 50.0)


class SpyNotifier:
    def __init__(self):
        self.events = []

    def notify(self, user_id, event):
        self.events.append(event)


def _fill_event(ts, **p):
    return {"user_id": UID, "kind": "order_fill", "ts": ts, "payload": p}


def test_reconcile_job_ok_and_mismatch(mem):
    day = date(2026, 12, 2)
    ts = datetime(2026, 12, 2, 10, 0, tzinfo=ZoneInfo("America/New_York")).isoformat()
    mem.tables["trade_events"].append(_fill_event(ts, symbol="AAPL", side="buy", qty=10, price=100, fee=0))
    n = SpyNotifier()
    row = rj.reconcile_user(UID, {"api_key": "k", "secret_key": "s"}, day, FakeAdapter, n)
    assert row["status"] == "ok" and n.events == []
    assert mem.tables["reconciliations"][0]["end_marks"] == {"AAPL": 105}

    class Off(FakeAdapter):
        def get_daily_equity(self, day):
            return DailyEquity(day, 100_000, 99_000, -1000.0)

    row = rj.reconcile_user(UID, {"api_key": "k", "secret_key": "s"}, day, Off, n)
    assert row["status"] == "mismatch" and n.events and "reconciliation" in n.events[0]["payload"]["context"]
    assert len(mem.tables["reconciliations"]) == 1  # upsert by (user_id, day)


def test_reconcile_job_records_errors(mem):
    class Boom(FakeAdapter):
        def get_daily_equity(self, day):
            raise LookupError("no history")

    row = rj.reconcile_user(UID, {"api_key": "k", "secret_key": "s"}, date(2026, 12, 2), Boom, SpyNotifier())
    assert row["status"] == "error" and "no history" in row["problems"][0]
