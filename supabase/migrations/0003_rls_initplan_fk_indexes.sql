-- Week 1 perf hardening (Supabase advisors 0003_auth_rls_initplan + 0001_unindexed_foreign_keys).
-- 1) Wrap auth.uid() in a scalar subquery so Postgres evaluates it once per
--    statement instead of once per row. Semantics are unchanged.
alter policy profiles_self_select on public.profiles
    using (id = (select auth.uid()));
alter policy profiles_self_upsert on public.profiles
    with check (id = (select auth.uid()));
alter policy profiles_self_update on public.profiles
    using (id = (select auth.uid()));

alter policy broker_credentials_self on public.broker_credentials
    using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
alter policy strategies_self on public.strategies
    using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
alter policy runs_self on public.runs
    using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
alter policy trade_events_self on public.trade_events
    using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
alter policy positions_snapshots_self on public.positions_snapshots
    using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
alter policy notification_settings_self on public.notification_settings
    using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
alter policy notifications_log_self on public.notifications_log
    using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- 2) Covering indexes for the two foreign keys that had none.
create index if not exists runs_strategy_id_idx on public.runs (strategy_id);
create index if not exists trade_events_run_id_idx on public.trade_events (run_id);
