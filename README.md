# Algovect AI

Paper trading with verifiable performance. Strategies propose orders; a
deterministic risk engine (no LLM) sizes or rejects them; every fill is
journaled and reconciled daily against the broker's own P&L.

Launch scope: **paper only**, US equities + crypto via Alpaca.

```
algovect/                  core (broker-agnostic)
  broker/base.py           Broker protocol, capabilities, order/position types
  broker/alpaca.py         Alpaca paper adapter (US equity + crypto, refuses live)
  risk/engine.py           position / exposure / daily-loss caps + kill switch
  execution/router.py      the only path to submit_order: risk -> broker -> journal
  reconcile/daily.py       journal P&L vs broker P&L, 0.5% tolerance
alpaca_options_agent/      options agent (strategy, backtest, cost model), unchanged
apps/api/                  FastAPI + APScheduler worker  -> DigitalOcean App Platform
apps/web/                  Next.js 14 dashboard          -> Vercel
supabase/migrations/       schema + RLS (project: alpaca-options-saas)
.do/app.yaml               DigitalOcean spec (api + worker)
```

Origins: `apps/api`, `apps/web`, `alpaca_options_agent` and migrations 0001-0002
come from `utkubuzol/alpaca-options-agent`. Risk limits and the kill switch
behaviour are ported from `utkubuzol/freedom-agents`.

## Order path

```
strategy proposal ─▶ RiskEngine.check ─▶ Broker.submit_order ─▶ journal (order_fill)
                      │  kill switch, daily loss (auto-trips the switch),
                      │  position cap, exposure cap, open positions, cash
                      ▼
                 order_risk event (approved / reasons)

worker, 16:30 New York, Mon-Fri ─▶ reconcile_day ─▶ reconciliations table
                                                   └▶ Telegram alarm if not ok
```

A test (`tests/algovect/test_router.py`) fails if any module outside the
router or a broker adapter calls `submit_order`.

## Develop

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r apps/api/requirements.txt pytest ruff
pip install -e .
pytest -q                                   # core
(cd apps/api && PYTHONPATH=. pytest -q)     # API
(cd apps/web && npm ci && npm run dev)      # dashboard on :3000
```

API locally: `cp apps/api/.env.example apps/api/.env`, fill it in (never commit
it), then `cd apps/api && uvicorn app.main:app --reload` and `python worker.py`.

Deploy: see [DEPLOY.md](DEPLOY.md).
