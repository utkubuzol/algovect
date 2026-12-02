"use client";

export const dynamic = "force-dynamic";
import { useEffect, useState } from "react";
import { apiGet, apiSend } from "@/lib/api";
import { Card, Btn } from "@/components/ui";
import { PageHeader } from "@/components/PageHeader";

// Algovect engine strategies: US equities + crypto through the risk engine.
// Week 2 adds backtests and more strategy types; legacy options strategies
// stay listed (read-only) so nothing in the database is hidden.

const EMPTY = {
  name: "BTC + SPY trend (paper)",
  enabled: false,
  mode: "trade",
  universe: "BTC/USD,ETH/USD,SPY",
  strategy_types: ["sma_cross"],
  interval_minutes: 60,
  params: { sma_fast: 10, sma_slow: 30, order_pct: 0.03, timeframe: "1Hour" },
};

function Num({ label, value, onChange, step = "1", help }: any) {
  return (
    <label className="block">
      <span className="text-sm">{label}</span>
      <input className="w-full mt-1" value={value} step={step} type="number"
        onChange={(e) => onChange(e.target.value === "" ? "" : Number(e.target.value))} />
      {help && <span className="text-xs text-axis">{help}</span>}
    </label>
  );
}

export default function StrategiesPage() {
  const [list, setList] = useState<any[]>([]);
  const [editing, setEditing] = useState<any | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = () => apiGet("/api/strategies").then((d) => setList(d.strategies || [])).catch((e) => setMsg(String(e)));
  useEffect(() => {
    load();
  }, []);

  async function save() {
    setMsg(null);
    const body = {
      ...editing,
      universe: String(editing.universe).split(",").map((s: string) => s.trim()).filter(Boolean),
      params: { ...editing.params, order_pct: Number(editing.params.order_pct) },
    };
    try {
      if (editing.id) await apiSend(`/api/strategies/${editing.id}`, "PUT", body);
      else await apiSend("/api/strategies", "POST", body);
      setEditing(null);
      load();
    } catch (e: any) {
      setMsg(String(e));
    }
  }

  async function act(path: string, method: string, note: string) {
    setMsg(null);
    try {
      await apiSend(path, method);
      setMsg(note);
      load();
    } catch (e: any) {
      setMsg(String(e));
    }
  }

  const engine = (s: any) => (s.strategy_types || []).includes("sma_cross");
  const p = editing?.params || {};
  const setP = (k: string, v: any) => setEditing({ ...editing, params: { ...p, [k]: v } });

  return (
    <div className="space-y-4">
      <PageHeader title="Strategies" right={<Btn onClick={() => setEditing({ ...EMPTY })}>+ New strategy</Btn>} />
      <p className="text-xs text-muted max-w-2xl">
        Every order a strategy proposes goes through your risk limits first (Risk page). Crypto symbols use a
        slash, e.g. <span className="font-mono">BTC/USD</span>; they trade 24/7. Equities only trade during US market
        hours. Paper accounts only.
      </p>
      {msg && <div className="text-xs text-amber-400">{msg}</div>}

      {editing && (
        <Card title={editing.id ? "Edit strategy" : "New strategy · moving-average crossover"}>
          <div className="grid md:grid-cols-2 gap-4">
            <label className="block md:col-span-2">
              <span className="text-sm">Name</span>
              <input className="w-full mt-1" value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
            </label>
            <label className="block md:col-span-2">
              <span className="text-sm">Symbols</span>
              <input className="w-full mt-1 font-mono" value={editing.universe}
                onChange={(e) => setEditing({ ...editing, universe: e.target.value.toUpperCase() })} />
              <span className="text-xs text-axis">Comma-separated. Buys when the fast average crosses above the slow one, sells when it falls below.</span>
            </label>
            <Num label="Fast average (bars)" value={p.sma_fast} onChange={(v: any) => setP("sma_fast", v)} />
            <Num label="Slow average (bars)" value={p.sma_slow} onChange={(v: any) => setP("sma_slow", v)} />
            <label className="block">
              <span className="text-sm">Bar size</span>
              <select className="w-full mt-1" value={p.timeframe} onChange={(e) => setP("timeframe", e.target.value)}>
                <option value="15Min">15 minutes</option>
                <option value="1Hour">1 hour</option>
                <option value="1Day">1 day</option>
              </select>
            </label>
            <Num label="Order size (% of equity)" value={+(p.order_pct * 100).toFixed(2)} step="0.5"
              onChange={(v: any) => setP("order_pct", v === "" ? "" : v / 100)}
              help="Risk limits can still size it down." />
            <Num label="Run every (minutes)" value={editing.interval_minutes}
              onChange={(v: any) => setEditing({ ...editing, interval_minutes: v })} />
            <label className="block">
              <span className="text-sm">Mode</span>
              <select className="w-full mt-1" value={editing.mode} onChange={(e) => setEditing({ ...editing, mode: e.target.value })}>
                <option value="trade">Trade (paper orders)</option>
                <option value="scan">Scan (signals only)</option>
              </select>
            </label>
          </div>
          <div className="flex gap-2 mt-4">
            <Btn onClick={save}>Save</Btn>
            <Btn variant="ghost" onClick={() => setEditing(null)}>Cancel</Btn>
          </div>
        </Card>
      )}

      <div className="grid gap-3">
        {list.map((s) => (
          <Card key={s.id}>
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div>
                <div className="font-medium">
                  {s.name}{" "}
                  <span className="text-[10px] rounded bg-bg px-1.5 py-0.5 text-muted">{engine(s) ? s.mode : "legacy options"}</span>
                </div>
                <div className="text-xs text-muted mt-1">
                  {(s.universe || []).join(", ")}
                  {engine(s) && ` · SMA ${s.params?.sma_fast ?? 10}/${s.params?.sma_slow ?? 30} · ${s.params?.timeframe ?? "1Hour"} · ${((s.params?.order_pct ?? 0.03) * 100).toFixed(1)}%`}
                  {` · every ${s.interval_minutes}m`}
                  {s.last_run_at && ` · last ${new Date(s.last_run_at).toLocaleString()}`}
                </div>
              </div>
              <div className="flex gap-2 items-center">
                {engine(s) && (
                  <>
                    <Btn variant="ghost" onClick={() => act(`/api/strategies/${s.id}/run?mode=scan`, "POST", "Scan queued. Signals appear in the Journal.")}>Scan now</Btn>
                    <Btn variant="ghost" onClick={() => setEditing({ ...s, universe: (s.universe || []).join(","), params: { ...EMPTY.params, ...s.params } })}>Edit</Btn>
                  </>
                )}
                <Btn variant={s.enabled ? "danger" : "primary"}
                  onClick={() => act(`/api/strategies/${s.id}/enabled?enabled=${!s.enabled}`, "PATCH", s.enabled ? "Paused." : "Enabled. The worker picks it up within a minute.")}>
                  {s.enabled ? "Pause" : "Enable"}
                </Btn>
              </div>
            </div>
          </Card>
        ))}
        {list.length === 0 && !editing && (
          <Card>
            <p className="text-sm text-muted">No strategies yet. Create one, enable it, and watch the Journal.</p>
          </Card>
        )}
      </div>
    </div>
  );
}
