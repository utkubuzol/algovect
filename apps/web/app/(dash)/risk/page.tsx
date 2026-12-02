"use client";

export const dynamic = "force-dynamic";
import { useEffect, useState } from "react";
import { apiGet, apiSend } from "@/lib/api";
import { Card, Btn } from "@/components/ui";
import { Reveal } from "@/components/Reveal";
import { PageHeader } from "@/components/PageHeader";

type Limits = {
  max_position_pct: number;
  max_exposure_pct: number;
  max_daily_loss_pct: number;
  max_open_positions: number;
};
type Risk = { limits: Limits; kill_switch: boolean; kill_reason: string | null };

const FIELDS: { key: keyof Limits; label: string; help: string; pct: boolean }[] = [
  { key: "max_position_pct", label: "Max position size", help: "Share of equity one symbol may take.", pct: true },
  { key: "max_exposure_pct", label: "Max total exposure", help: "Share of equity across all open positions.", pct: true },
  { key: "max_daily_loss_pct", label: "Daily loss limit", help: "Loss vs. yesterday's close that trips the kill switch.", pct: true },
  { key: "max_open_positions", label: "Max open positions", help: "New symbols are refused beyond this.", pct: false },
];

export default function RiskPage() {
  const [risk, setRisk] = useState<Risk | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () =>
    apiGet<Risk>("/api/risk")
      .then((r) => {
        setRisk(r);
        setDraft(
          Object.fromEntries(
            FIELDS.map((f) => [f.key, f.pct ? String(+(r.limits[f.key] * 100).toFixed(2)) : String(r.limits[f.key])]),
          ),
        );
      })
      .catch((e) => setMsg(String(e)));

  useEffect(() => {
    load();
  }, []);

  async function toggle() {
    if (!risk) return;
    const on = !risk.kill_switch;
    if (!on && !window.confirm("Release the kill switch and allow new orders again?")) return;
    setBusy(true);
    try {
      await apiSend("/api/risk/kill-switch", "POST", { on, reason: "manual (dashboard)" });
      await load();
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    const body: Record<string, number> = {};
    for (const f of FIELDS) {
      const v = Number(draft[f.key]);
      if (Number.isNaN(v)) return setMsg(`${f.label}: not a number`);
      body[f.key] = f.pct ? v / 100 : Math.round(v);
    }
    setBusy(true);
    setMsg(null);
    try {
      await apiSend("/api/risk/limits", "PUT", body);
      await load();
      setMsg("Limits saved.");
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (!risk) return <div className="text-sm text-muted">{msg || "Loading…"}</div>;
  const on = risk.kill_switch;

  return (
    <div className="space-y-6">
      <PageHeader title="Risk" />

      <Reveal>
        <div
          className={`rounded-2xl border p-6 flex items-center justify-between gap-6 ${
            on ? "border-rose-500/60 bg-rose-500/10" : "border-border bg-panel"
          }`}
          data-reticle
        >
          <div>
            <div className="text-[11px] uppercase tracking-[0.14em] text-axis">Kill switch</div>
            <div className={`text-2xl font-medium mt-2 ${on ? "text-neg" : "text-pos"}`}>
              {on ? "ENGAGED — no new risk" : "Off — trading allowed"}
            </div>
            <p className="text-xs text-muted mt-2 max-w-md">
              {on
                ? `Reason: ${risk.kill_reason || "—"}. Closing existing positions is still allowed.`
                : "Trips on its own when the daily loss limit is hit. Only you can release it."}
            </p>
          </div>
          <button
            onClick={toggle}
            disabled={busy}
            className={`shrink-0 rounded-full px-6 py-3 text-sm font-semibold transition-colors ${
              on ? "bg-panel border border-border text-fg hover:border-accent" : "bg-rose-600 text-white hover:bg-rose-500"
            }`}
          >
            {on ? "Release" : "Stop all trading"}
          </button>
        </div>
      </Reveal>

      <Reveal delay={60}>
        <Card title="Limits" right={<Btn onClick={save} disabled={busy}>Save</Btn>}>
          <div className="grid md:grid-cols-2 gap-4">
            {FIELDS.map((f) => (
              <label key={f.key} className="block">
                <span className="text-sm">{f.label}</span>
                <div className="flex items-center gap-2 mt-1">
                  <input
                    value={draft[f.key] ?? ""}
                    onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
                    className="w-28"
                    inputMode="decimal"
                  />
                  <span className="text-xs text-muted">{f.pct ? "% of equity" : "positions"}</span>
                </div>
                <span className="text-xs text-axis">{f.help}</span>
              </label>
            ))}
          </div>
          {msg && <p className="text-xs text-muted mt-3">{msg}</p>}
        </Card>
      </Reveal>
    </div>
  );
}
