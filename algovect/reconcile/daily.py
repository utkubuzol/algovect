"""Daily reconciliation: does our journal's P&L match the broker's?

Journal P&L for a day uses the mark-to-market identity

    P&L = sum(end_qty * end_px - start_qty * start_px)    (change in holdings value)
        - sum(buy qty * px + fee) + sum(sell qty * px - fee)  (cash spent / received)

built only from fills the OrderRouter journaled, plus start/end marks. Broker
P&L is Alpaca's portfolio-history profit_loss for the same New York day, which
excludes deposits and withdrawals. If |journal - broker| exceeds the tolerance
(default 0.5% of start equity) or a held quantity disagrees, the day fails and
an alarm goes out.

Caveat: the account must trade only through the OrderRouter. Positions opened
elsewhere (manual trades, the legacy options agent) show up as a mismatch,
which is the point: the journal is then not the full story.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Mapping, Optional

from algovect.broker.base import DailyEquity, Position, norm_symbol

DEFAULT_TOLERANCE_PCT = 0.005
QTY_EPS = 1e-6
# Alpaca takes crypto fees in the coin itself, so a 0.01 BTC buy can leave
# 0.009975 BTC. Quantities within this relative gap count as equal.
QTY_REL_TOL = 0.005


@dataclass
class ReconciliationResult:
    day: date
    journal_pnl: float
    broker_pnl: float
    diff: float
    diff_pct: float
    tolerance_pct: float
    ok: bool
    status: str  # "ok" | "mismatch" | "incomplete"
    problems: List[str] = field(default_factory=list)
    end_marks: Dict[str, float] = field(default_factory=dict)
    end_qty: Dict[str, float] = field(default_factory=dict)

    def to_row(self) -> dict:
        d = asdict(self)
        d["day"] = self.day.isoformat()
        return d


def _qty_by_symbol(fills: Iterable[Mapping]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for f in fills:
        sign = 1.0 if f["side"] == "buy" else -1.0
        sym = norm_symbol(f["symbol"])
        out[sym] = out.get(sym, 0.0) + sign * float(f["qty"])
    return out


def journal_day_pnl(prior_fills: Iterable[Mapping], day_fills: Iterable[Mapping],
                    start_marks: Mapping[str, float], end_marks: Mapping[str, float]
                    ) -> tuple[float, Dict[str, float], List[str]]:
    """Returns (pnl, end_qty_by_symbol, problems)."""
    day_fills = list(day_fills)
    start_marks = {norm_symbol(k): v for k, v in start_marks.items()}
    end_marks = {norm_symbol(k): v for k, v in end_marks.items()}
    start_qty = _qty_by_symbol(prior_fills)
    end_qty = dict(start_qty)
    cash = 0.0
    for f in day_fills:
        q, px, fee = float(f["qty"]), float(f["price"]), float(f.get("fee") or 0.0)
        sym = norm_symbol(f["symbol"])
        if f["side"] == "buy":
            cash -= q * px + fee
            end_qty[sym] = end_qty.get(sym, 0.0) + q
        else:
            cash += q * px - fee
            end_qty[sym] = end_qty.get(sym, 0.0) - q

    problems: List[str] = []
    holdings_change = 0.0
    for sym in set(start_qty) | set(end_qty):
        sq, eq = start_qty.get(sym, 0.0), end_qty.get(sym, 0.0)
        if abs(sq) > QTY_EPS:
            if sym not in start_marks:
                problems.append(f"no start mark for {sym}")
                continue
            holdings_change -= sq * float(start_marks[sym])
        if abs(eq) > QTY_EPS:
            if sym not in end_marks:
                problems.append(f"no end mark for {sym}")
                continue
            holdings_change += eq * float(end_marks[sym])
    end_qty = {s: q for s, q in end_qty.items() if abs(q) > QTY_EPS}
    return holdings_change + cash, end_qty, problems


def reconcile_day(day: date, prior_fills: Iterable[Mapping], day_fills: Iterable[Mapping],
                  start_marks: Mapping[str, float], broker_positions: List[Position],
                  broker_day: DailyEquity, tolerance_pct: float = DEFAULT_TOLERANCE_PCT,
                  end_marks: Optional[Mapping[str, float]] = None) -> ReconciliationResult:
    marks = {norm_symbol(k): v for k, v in (end_marks or {}).items()}
    for p in broker_positions:
        marks.setdefault(norm_symbol(p.symbol), p.current_price)

    pnl, jq, problems = journal_day_pnl(prior_fills, day_fills, start_marks, marks)

    bq = {norm_symbol(p.symbol): p.qty for p in broker_positions if abs(p.qty) > QTY_EPS}
    qty_mismatch = False
    for sym in sorted(set(jq) | set(bq)):
        a, b = jq.get(sym, 0.0), bq.get(sym, 0.0)
        if abs(a - b) > max(QTY_EPS, QTY_REL_TOL * max(abs(a), abs(b))):
            qty_mismatch = True
            problems.append(f"qty mismatch {sym}: journal {jq.get(sym, 0.0)} vs broker {bq.get(sym, 0.0)}")

    diff = pnl - broker_day.profit_loss
    base = broker_day.start_equity if broker_day.start_equity > 0 else 1.0
    diff_pct = abs(diff) / base
    missing_marks = any(p.startswith("no ") for p in problems)
    if missing_marks:
        status = "incomplete"
    elif qty_mismatch or diff_pct > tolerance_pct:
        status = "mismatch"
        if diff_pct > tolerance_pct:
            problems.append(f"P&L diff {diff:+.2f} ({diff_pct:.3%}) > tolerance {tolerance_pct:.2%}")
    else:
        status = "ok"
    return ReconciliationResult(
        day=day, journal_pnl=round(pnl, 6), broker_pnl=broker_day.profit_loss, diff=round(diff, 6),
        diff_pct=diff_pct, tolerance_pct=tolerance_pct, ok=status == "ok", status=status,
        problems=problems, end_marks={s: marks[s] for s in jq if s in marks}, end_qty=jq,
    )
