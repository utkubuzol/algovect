"use client";

export const dynamic = "force-dynamic";
import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiGet } from "@/lib/api";
import { Card, Stat, money, tone } from "@/components/ui";
import { Reveal } from "@/components/Reveal";
import { Ticker } from "@/components/Ticker";
import { PageHeader } from "@/components/PageHeader";

const ACCENT = "#26D9E4";
const AXIS = "#7D8A9C";

export default function DashboardPage() {
  const [pnl, setPnl] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [recs, setRecs] = useState<any[]>([]);
  const [risk, setRisk] = useState<any>(null);

  useEffect(() => {
    apiGet("/api/pnl").then(setPnl).catch((e) => setErr(String(e)));
    apiGet("/api/risk/reconciliations").then((d) => setRecs(d.reconciliations || [])).catch(() => {});
    apiGet("/api/risk").then(setRisk).catch(() => {});
  }, []);

  if (err)
    return (
      <div className="text-sm text-neg">
        {err.includes("no Alpaca credentials")
          ? "Add your Alpaca paper keys in Settings to see PnL."
          : err}
      </div>
    );
  if (!pnl) return <div className="text-sm text-muted">Loading…</div>;

  const p = pnl.pnl;
  const curve = (pnl.equity_curve || []).map((c: any) => ({
    ts: new Date(c.ts).toLocaleDateString(),
    equity: c.equity,
  }));

  return (
    <div className="space-y-6">
      <PageHeader title="Overview" />
      <Ticker />

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Stat label="Total PnL" value={money(p.total)} sub={`${p.total_return_pct ?? 0}%`} tone={tone(p.total)} />
        <Stat label="Realized" value={money(p.realized_implied)} tone={tone(p.realized_implied)} />
        <Stat label="Unrealized" value={money(p.unrealized)} tone={tone(p.unrealized)} />
        <Stat label="Today" value={money(p.today)} sub={`${p.today_return_pct ?? 0}%`} tone={tone(p.today)} />
      </div>

      <Reveal>
        <Card title="Equity curve">
          {curve.length < 2 ? (
            <p className="text-xs text-muted">Not enough snapshots yet — runs populate this.</p>
          ) : (
            <div style={{ height: 240 }}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={curve}>
                  <defs>
                    <linearGradient id="eq" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={ACCENT} stopOpacity={0.4} />
                      <stop offset="100%" stopColor={ACCENT} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="ts" tick={{ fontSize: 11, fill: AXIS }} />
                  <YAxis
                    domain={["auto", "auto"]}
                    tick={{ fontSize: 11, fill: AXIS }}
                    width={70}
                    tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
                  />
                  <Tooltip
                    contentStyle={{ background: "#07090D", border: "1px solid #1C232D" }}
                    formatter={(v: any) => money(v)}
                  />
                  <Area type="monotone" dataKey="equity" stroke={ACCENT} fill="url(#eq)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </Reveal>

      <div className="grid md:grid-cols-2 gap-3">
        <Reveal delay={60}>
          <Card
            title="Broker reconciliation"
            right={
              risk && (
                <a href="/risk" className={`text-[11px] ${risk.kill_switch ? "text-neg" : "text-pos"}`}>
                  {risk.kill_switch ? "● kill switch on" : "● trading allowed"}
                </a>
              )
            }
          >
            {recs.length === 0 ? (
              <p className="text-xs text-muted">
                Runs every weekday at 16:30 New York time. The first result appears after your first
                trading day: our journal&rsquo;s P&amp;L vs. Alpaca&rsquo;s, 0.5% tolerance.
              </p>
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-[11px] text-axis text-left">
                    <th className="font-normal">Day</th>
                    <th className="font-normal text-right">Journal</th>
                    <th className="font-normal text-right">Broker</th>
                    <th className="font-normal text-right">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {recs.slice(0, 7).map((r: any) => (
                    <tr key={r.day} className="border-t border-border" title={(r.problems || []).join("\n")}>
                      <td className="py-1 font-mono text-xs">{r.day}</td>
                      <td className="text-right">{money(r.journal_pnl)}</td>
                      <td className="text-right">{money(r.broker_pnl)}</td>
                      <td className={`text-right text-xs ${r.status === "ok" ? "text-pos" : "text-neg"}`}>
                        {r.status === "ok" ? "✓ ok" : `✗ ${r.status}`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </Reveal>
        <Reveal delay={120}>
          <Card title="Open positions">
            <table className="w-full text-sm">
              <tbody>
                {(pnl.open_positions || []).slice(0, 8).map((pos: any) => (
                  <tr key={pos.symbol} className="border-t border-border">
                    <td className="py-1 font-mono text-xs">{pos.symbol}</td>
                    <td className="text-right">{pos.qty}</td>
                    <td className={`text-right ${pos.unrealized_pl >= 0 ? "text-pos" : "text-neg"}`}>
                      {money(pos.unrealized_pl)}
                    </td>
                  </tr>
                ))}
                {(pnl.open_positions || []).length === 0 && (
                  <tr>
                    <td className="py-2 text-xs text-muted">No open positions.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </Card>
        </Reveal>
      </div>
    </div>
  );
}
