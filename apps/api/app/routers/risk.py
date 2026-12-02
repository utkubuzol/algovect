"""Risk settings, kill switch and reconciliation history."""
from __future__ import annotations

from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from algovect.risk.engine import RiskLimits
from app import risk_store
from app.deps import get_current_user, get_supa
from app.supa import Supa

router = APIRouter(prefix="/api/risk", tags=["risk"])


class KillSwitchIn(BaseModel):
    on: bool
    reason: str = Field(default="manual", max_length=200)


class LimitsIn(BaseModel):
    max_position_pct: Optional[float] = None
    max_exposure_pct: Optional[float] = None
    max_daily_loss_pct: Optional[float] = None
    max_open_positions: Optional[int] = None


@router.get("")
async def get_risk(user: Dict = Depends(get_current_user)) -> Dict:
    row = await run_in_threadpool(risk_store.load_row, user["id"])
    limits = RiskLimits.from_dict(row.get("limits"))
    return {"limits": limits.__dict__, "kill_switch": bool(row.get("kill_switch")),
            "kill_reason": row.get("kill_reason")}


@router.post("/kill-switch")
async def kill_switch(body: KillSwitchIn, user: Dict = Depends(get_current_user)) -> Dict:
    await run_in_threadpool(risk_store.save_kill_switch, user["id"], body.on,
                            body.reason if body.on else "")
    return {"kill_switch": body.on}


@router.put("/limits")
async def put_limits(body: LimitsIn, user: Dict = Depends(get_current_user)) -> Dict:
    row = await run_in_threadpool(risk_store.load_row, user["id"])
    merged = {**RiskLimits.from_dict(row.get("limits")).__dict__,
              **{k: v for k, v in body.model_dump().items() if v is not None}}
    try:
        limits = RiskLimits(**merged)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    await run_in_threadpool(risk_store.save_limits, user["id"], limits)
    return {"limits": limits.__dict__}


@router.get("/reconciliations")
async def reconciliations(user: Dict = Depends(get_current_user), supa: Supa = Depends(get_supa)) -> Dict:
    rows = await supa.select("reconciliations", eq={"user_id": user["id"]}, order="day.desc", limit=60)
    return {"reconciliations": rows}
