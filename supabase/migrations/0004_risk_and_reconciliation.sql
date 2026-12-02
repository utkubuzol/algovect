-- Week 1: per-user risk settings (incl. kill switch) and daily reconciliation results.
-- Both tables are read-only for end users through RLS. Writes go through the
-- FastAPI backend (service role), which validates limits before saving, so a
-- user cannot loosen limits or flip the switch around the API's checks.

create table if not exists public.risk_settings (
    user_id          uuid primary key references auth.users (id) on delete cascade,
    limits           jsonb not null default '{}'::jsonb,
    kill_switch      boolean not null default false,
    kill_reason      text,
    kill_changed_at  timestamptz,
    updated_at       timestamptz not null default now()
);
alter table public.risk_settings enable row level security;
create policy risk_settings_self_select on public.risk_settings
    for select using (user_id = (select auth.uid()));

create table if not exists public.reconciliations (
    id           bigint generated always as identity primary key,
    user_id      uuid not null references auth.users (id) on delete cascade,
    day          date not null,
    status       text not null check (status in ('ok', 'mismatch', 'incomplete', 'error')),
    journal_pnl  numeric,
    broker_pnl   numeric,
    diff         numeric,
    diff_pct     numeric,
    tolerance_pct numeric,
    problems     jsonb not null default '[]'::jsonb,
    end_marks    jsonb not null default '{}'::jsonb,
    end_qty      jsonb not null default '{}'::jsonb,
    created_at   timestamptz not null default now(),
    unique (user_id, day)
);
alter table public.reconciliations enable row level security;
create policy reconciliations_self_select on public.reconciliations
    for select using (user_id = (select auth.uid()));
