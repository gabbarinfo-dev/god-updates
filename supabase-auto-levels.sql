-- Automatic warn/block: phones send "scam" or "not_scam" verdicts; the hourly pack builder reads the totals.

alter table public.reports add column if not exists flagged boolean not null default false;   -- G.O.D itself flagged it on the phone
alter table public.reports add column if not exists verdict text not null default 'scam';
alter table public.reports drop constraint if exists reports_verdict_check;
alter table public.reports add constraint reports_verdict_check check (verdict in ('scam', 'not_scam'));

-- One device: one "scam" and/or one "not_scam" per thing.
alter table public.reports drop constraint if exists reports_kind_value_device_key;
alter table public.reports drop constraint if exists reports_one_per_device;
alter table public.reports add constraint reports_one_per_device unique (kind, value, device, verdict);

create index if not exists reports_recent on public.reports (created_at);

-- Totals for the last 30 days, only for things at least 2 different phones called a scam.
-- Callable by the public pack builder; reveals only totals, never which phone reported what.
create or replace function public.auto_levels()
returns table (kind text, value text, phones bigint, flagged_phones bigint, not_scam bigint,
               first_reported timestamptz, last_reported timestamptz)
language sql stable security definer set search_path = public as $$
  select r.kind, r.value,
         count(distinct r.device) filter (where r.verdict = 'scam')                  as phones,
         count(distinct r.device) filter (where r.verdict = 'scam' and r.flagged)    as flagged_phones,
         count(distinct r.device) filter (where r.verdict = 'not_scam')              as not_scam,
         min(r.created_at) filter (where r.verdict = 'scam')                          as first_reported,
         max(r.created_at) filter (where r.verdict = 'scam')                          as last_reported
  from public.reports r
  where r.created_at > now() - interval '30 days'
  group by r.kind, r.value
  having count(distinct r.device) filter (where r.verdict = 'scam') >= 2
$$;
revoke all on function public.auto_levels() from public;
grant execute on function public.auto_levels() to anon;

-- Numbers / websites the G.O.D team says must NEVER be blocked (bank helplines, government…).
create table if not exists public.never_block (
  kind  text not null check (kind in ('link', 'number')),
  value text not null,
  note  text,
  primary key (kind, value)
);
alter table public.never_block enable row level security;
drop policy if exists "anyone can read never_block" on public.never_block;
create policy "anyone can read never_block" on public.never_block for select to anon using (true);
grant select on public.never_block to anon;
