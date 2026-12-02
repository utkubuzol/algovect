import pathlib
import re

import pytest

from algovect.broker.base import AssetClass, OrderRequest, OrderSide
from algovect.execution.router import OrderRouter
from algovect.risk.engine import KillSwitch, RiskEngine, RiskLimits
from tests.algovect.fakes import FakeBroker, ListJournal

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_router_sizes_submits_and_journals_fill():
    b, j = FakeBroker(prices={"AAPL": 200.0}), ListJournal()
    r = OrderRouter(b, RiskEngine(RiskLimits(max_position_pct=0.03)), j)
    out = r.route(OrderRequest("AAPL", OrderSide.BUY, 100, AssetClass.US_EQUITY))
    assert out.decision.approved and b.submitted[0].qty == 15
    assert b.submitted[0].client_order_id.startswith("av-")
    assert j.fills[0].qty == 15 and j.fills[0].price == 200.0 and j.fills[0].expected_price == 200.0


def test_router_does_not_submit_when_risk_rejects():
    b, j = FakeBroker(prices={"AAPL": 200.0}), ListJournal()
    r = OrderRouter(b, RiskEngine(RiskLimits(), KillSwitch(engaged=True, reason="test")), j)
    out = r.route(OrderRequest("AAPL", OrderSide.BUY, 1, AssetClass.US_EQUITY))
    assert not out.decision.approved and b.submitted == [] and j.decisions[0][1] is False


def test_router_refuses_live_broker():
    class Live(FakeBroker):
        capabilities = type(FakeBroker.capabilities)(**{**FakeBroker.capabilities.__dict__, "paper": False})
    with pytest.raises(RuntimeError):
        OrderRouter(Live(), RiskEngine(RiskLimits()), ListJournal())


def test_no_code_path_submits_orders_around_the_router():
    """Only the router (and broker adapters that define it) may call submit_order."""
    allowed = {ROOT / "algovect/execution/router.py"}
    offenders = []
    for path in (ROOT / "algovect").rglob("*.py"):
        if path in allowed or "broker" in path.parts:
            continue
        if re.search(r"\.submit_order\(", path.read_text()):
            offenders.append(str(path))
    for path in (ROOT / "apps/api").rglob("*.py"):
        if "tests" in path.parts:
            continue
        if re.search(r"\.submit_order\(", path.read_text()):
            offenders.append(str(path))
    assert offenders == []
