"""Run one Algovect-engine strategy (e.g. sma_cross) for one user.

Same bookkeeping as app.cycle (a `runs` row, events in `trade_events`), but
orders go through algovect's OrderRouter, so the risk engine, the kill switch
and daily reconciliation all apply.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Dict

from algovect.broker.alpaca import AlpacaPaperAdapter
from algovect.execution.router import OrderRouter
from algovect.strategy.runner import SignalResult, run_signal_cycle
from algovect.strategy.sma import SmaCross
from app import risk_store, supa_sync
from app.db_journal import DBJournal
from app.notifier import Notifier
from app.router_journal import RouterJournal

logger = logging.getLogger("saas.algovect_cycle")

DEFAULTS = {"sma_fast": 10, "sma_slow": 30, "order_pct": 0.03, "timeframe": "1Hour"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_algovect_cycle(user_id: str, strategy: Dict, creds: Dict, mode: str,
                       broker_factory=AlpacaPaperAdapter) -> Dict:
    params = {**DEFAULTS, **(strategy.get("params") or {})}
    run = supa_sync.insert("runs", {"user_id": user_id, "strategy_id": strategy.get("id"),
                                    "mode": mode, "status": "running"})
    run_id = run["id"]
    db = DBJournal(user_id=user_id, run_id=run_id, notify_kinds=("order_fill", "error"))
    try:
        broker = broker_factory(creds["api_key"], creds["secret_key"], paper=True)
        router = None
        if mode == "trade":
            engine = risk_store.engine_for(user_id, notifier=Notifier())
            router = OrderRouter(broker, engine, RouterJournal(user_id, run_id, db=db))

        def on_signal(r: SignalResult) -> None:
            db._write("signal", {"symbol": r.symbol, "signal": r.signal, "action": r.action,
                                 "detail": r.detail, "approved": r.approved, "qty": r.qty,
                                 "reasons": r.reasons}, underlying=r.symbol)

        results = run_signal_cycle(
            broker, router, strategy.get("universe") or [],
            SmaCross(int(params["sma_fast"]), int(params["sma_slow"])),
            float(params["order_pct"]), params["timeframe"], on_signal)
        summary = {"engine": "algovect", "symbols": len(results),
                   "actions": {a: sum(1 for r in results if r.action == a)
                               for a in ("buy", "sell", "hold", "skip")}}
        supa_sync.update("runs", {"status": "ok", "finished_at": _now(), "summary": summary},
                         eq={"id": run_id})
        if strategy.get("id"):
            supa_sync.update("strategies", {"last_run_at": _now()}, eq={"id": strategy["id"]})
        return {"run_id": run_id, "status": "ok", "summary": summary}
    except Exception as e:  # noqa: BLE001
        logger.exception("algovect cycle failed for user=%s strategy=%s", user_id, strategy.get("id"))
        db.error("cycle", str(e))
        supa_sync.update("runs", {"status": "error", "finished_at": _now(), "summary": {"error": str(e)}},
                         eq={"id": run_id})
        raise


def is_algovect_strategy(strategy: Dict) -> bool:
    return "sma_cross" in (strategy.get("strategy_types") or [])
