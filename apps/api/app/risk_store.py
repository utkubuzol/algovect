"""Per-user risk settings and kill switch, persisted in `risk_settings`.

The kill switch's state lives in Postgres so the API (manual switch) and the
worker (automatic daily-loss trip) see the same value.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Dict, Optional

from algovect.risk.engine import KillSwitch, RiskEngine, RiskLimits
from app import supa_sync

logger = logging.getLogger("saas.risk")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_row(user_id: str) -> Dict:
    row = supa_sync.select("risk_settings", eq={"user_id": user_id}, single=True)
    return row or {"user_id": user_id, "limits": {}, "kill_switch": False, "kill_reason": None}


def save_kill_switch(user_id: str, on: bool, reason: str) -> Dict:
    return supa_sync.upsert("risk_settings", {
        "user_id": user_id, "kill_switch": on, "kill_reason": reason or None,
        "kill_changed_at": _now(), "updated_at": _now(),
    }, on_conflict="user_id")


def save_limits(user_id: str, limits: RiskLimits) -> Dict:
    return supa_sync.upsert("risk_settings", {
        "user_id": user_id, "limits": limits.__dict__.copy(), "updated_at": _now(),
    }, on_conflict="user_id")


def engine_for(user_id: str, row: Optional[Dict] = None, notifier=None) -> RiskEngine:
    row = row or load_row(user_id)

    def persist(on: bool, reason: str) -> None:
        try:
            save_kill_switch(user_id, on, reason)
        except Exception:  # noqa: BLE001
            logger.exception("could not persist kill switch for %s", user_id)
        if on and notifier is not None:
            try:
                notifier.notify(user_id, {"kind": "error", "underlying": None,
                                          "payload": {"context": "kill_switch", "message": reason}})
            except Exception:  # noqa: BLE001
                logger.exception("kill switch notify failed")

    ks = KillSwitch(engaged=bool(row.get("kill_switch")), reason=row.get("kill_reason") or "",
                    on_change=persist)
    return RiskEngine(RiskLimits.from_dict(row.get("limits")), ks)
