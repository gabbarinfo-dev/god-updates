-- G.O.D Brain database. Phones can only ADD a report; they can never read other people's reports.
-- Only links/numbers are reported — never message text.

create table if not exists public.reports (
  id          bigserial primary key,
  kind        text not null check (kind in ('link', 'number')),
  value       text not null check (char_length(value) between 3 and 200),
  reason      text check (char_length(reason) <= 200),
  device      text not null check (char_length(device) between 16 and 64),  -- random id made by the app, not the phone's real id
  app_version text check (char_length(app_version) <= 30),
  created_at  timestamptz not null default now(),
  unique (kind, value, device)  -- one device can report the same thing only once
);

alter table public.reports enable row level security;
drop policy if exists "phones can add reports" on public.reports;
create policy "phones can add reports" on public.reports
  for insert to anon with check (true);
grant insert on public.reports to anon;
grant usage, select on sequence public.reports_id_seq to anon;

-- Stop one device flooding: max 30 reports per hour.
create or replace function public.limit_reports() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from public.reports
      where device = new.device and created_at > now() - interval '1 hour') >= 30 then
    raise exception 'too many reports';
  end if;
  return new;
end $$;
drop trigger if exists limit_reports on public.reports;
create trigger limit_reports before insert on public.reports
  for each row execute function public.limit_reports();

-- Things the G.O.D team has APPROVED as scams. This list goes to every phone, so it is public on purpose.
create table if not exists public.approved (
  id         bigserial primary key,
  kind       text not null check (kind in ('link', 'number')),
  value      text not null,
  note       text,
  added_at   timestamptz not null default now(),
  unique (kind, value)
);
alter table public.approved enable row level security;
drop policy if exists "anyone can read approved" on public.approved;
create policy "anyone can read approved" on public.approved for select to anon using (true);
grant select on public.approved to anon;

-- For the team (dashboard only, not visible to phones): what many different phones reported, not yet approved.
create or replace view public.review_queue with (security_invoker = true) as
select r.kind, r.value,
       count(distinct r.device) as phones,
       min(r.created_at) as first_reported,
       max(r.created_at) as last_reported,
       (array_agg(r.reason order by r.created_at desc))[1] as latest_reason
from public.reports r
where not exists (select 1 from public.approved a where a.kind = r.kind and a.value = r.value)
group by r.kind, r.value
order by phones desc, last_reported desc;
revoke all on public.review_queue from anon, authenticated;
