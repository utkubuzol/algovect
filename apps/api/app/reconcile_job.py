"""Daily reconciliation job: journal P&L vs Alpaca portfolio history.

Runs from the worker after the US close. For every user with broker
credentials it rebuilds the day's P&L from `order_fill` events, compares it
with Alpaca's own number, stores the result in `reconciliations`, and sends a
Telegram alarm when the gap is over tolerance (0.5% of start equity) or a
held quantity disagrees.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from typing import Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

from algovect.broker.alpaca import AlpacaPaperAdapter
from algovect.reconcile.daily import DEFAULT_TOLERANCE_PCT, reconcile_day
from app import supa_sync
from app.notifier import Notifier
from app.router_journal import FILL_KIND

logger = logging.getLogger("saas.reconcile")
NY = ZoneInfo("America/New_York")


def _day_bounds_utc(day: date) -> tuple[str, str]:
    start = datetime.combine(day, time(0), tzinfo=NY)
    end = start + timedelta(days=1)
    return start.isoformat(), end.isoformat()


def _fills(user_id: str, *, before: str, since: Optional[str] = None) -> List[Dict]:
    rows = supa_sync.select("trade_events", columns="ts,payload",
                            eq={"user_id": user_id, "kind": FILL_KIND},
                            lt={"ts": before}, gte={"ts": since} if since else None,
                            order="id.asc", limit=100_000)
    return [r["payload"] for r in rows]


def reconcile_user(user_id: str, creds: Dict, day: date,
                   broker_factory: Callable[..., AlpacaPaperAdapter] = AlpacaPaperAdapter,
                   notifier: Optional[Notifier] = None,
                   tolerance_pct: float = DEFAULT_TOLERANCE_PCT) -> Dict:
    start, end = _day_bounds_utc(day)
    try:
        broker = broker_factory(creds["api_key"], creds["secret_key"], paper=True)
        prior = _fills(user_id, before=start)
        today = _fills(user_id, before=end, since=start)
        prev = supa_sync.select("reconciliations", columns="end_marks",
                                eq={"user_id": user_id}, lt={"day": day.isoformat()},
                                order="day.desc", limit=1, single=True)
        result = reconcile_day(day, prior, today, (prev or {}).get("end_marks") or {},
                               broker.get_positions(), broker.get_daily_equity(day), tolerance_pct)
        row = {"user_id": user_id, **result.to_row()}
        row.pop("ok", None)
    except Exception as e:  # noqa: BLE001
        logger.exception("reconciliation failed for %s", user_id)
        row = {"user_id": user_id, "day": day.isoformat(), "status": "error", "problems": [str(e)]}

    supa_sync.upsert("reconciliations", row, on_conflict="user_id,day")
    if row["status"] != "ok":
        try:
            (notifier or Notifier()).notify(user_id, {
                "kind": "error", "underlying": None,
                "payload": {"context": "reconciliation",
                            "message": f"{day.isoformat()} {row['status']}: " + "; ".join(row.get("problems", [])[:3])},
            })
        except Exception:  # noqa: BLE001
            logger.exception("reconciliation alarm failed for %s", user_id)
    return row


def run_daily(creds_for: Callable[[str], Optional[Dict]], day: Optional[date] = None) -> List[Dict]:
    day = day or datetime.now(NY).date()
    users = supa_sync.select("broker_credentials", columns="user_id")
    out = []
    for u in users:
        creds = creds_for(u["user_id"])
        if creds:
            out.append(reconcile_user(u["user_id"], creds, day))
    logger.info("reconciliation %s: %d users, %d not ok", day, len(out),
                sum(1 for r in out if r["status"] != "ok"))
    return out
