-- Weed Rater database setup for Supabase.
-- Paste this whole file into Supabase: SQL Editor -> New query -> Run.
-- Safe to run again; it only creates what is missing.
--
-- BEFORE RUNNING: change the crew code on the last line to your own secret.
-- Friends need that code (plus an account) to see or add anything.

create extension if not exists pgcrypto;

-- ---------- tables ----------
create table if not exists public.profiles (
  id uuid primary key references auth.users on delete cascade,
  name text not null check (char_length(name) between 1 and 40),
  is_admin boolean not null default false,
  joined_at timestamptz not null default now()
);

create table if not exists public.crew_secret (
  id int primary key default 1 check (id = 1),
  code text not null
);
alter table public.crew_secret enable row level security; -- no policies: nobody can read it from the site

create table if not exists public.settings (
  id int primary key default 1 check (id = 1),
  scale int not null default 10 check (scale in (5, 10, 100))
);
insert into public.settings (id) values (1) on conflict do nothing;

create table if not exists public.ratings (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references public.profiles on delete cascade,
  strain text not null check (char_length(strain) between 1 and 80),
  company text not null default '' check (char_length(company) <= 80),
  form text not null default 'Flower',
  score numeric not null check (score >= 0 and score <= 1),   -- stored as a fraction, shown as x/scale
  sub jsonb not null default '{}',                             -- smell, taste, high, looks, burn (fractions)
  tried_on date,
  price text not null default '' check (char_length(price) <= 30),
  notes text not null default '' check (char_length(notes) <= 4000),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.notes (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references public.profiles on delete cascade,
  body text not null check (char_length(body) between 1 and 4000),
  created_at timestamptz not null default now()
);

-- ---------- helpers ----------
create or replace function public.is_member() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles where id = auth.uid())
$$;

create or replace function public.is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select coalesce((select is_admin from profiles where id = auth.uid()), false)
$$;

-- Join the crew with the secret code. The first person to join becomes admin.
create or replace function public.join_crew(p_code text, p_name text) returns boolean
language plpgsql security definer set search_path = public as $$
declare first_one boolean;
begin
  if auth.uid() is null then raise exception 'Sign in first'; end if;
  if not exists (select 1 from crew_secret where code = p_code) then
    raise exception 'Wrong crew code';
  end if;
  select not exists (select 1 from profiles) into first_one;
  insert into profiles (id, name, is_admin)
  values (auth.uid(), trim(p_name), first_one)
  on conflict (id) do update set name = excluded.name;
  return true;
end $$;

-- ---------- row level security ----------
alter table public.profiles enable row level security;
alter table public.settings enable row level security;
alter table public.ratings  enable row level security;
alter table public.notes    enable row level security;

drop policy if exists "members read profiles" on public.profiles;
create policy "members read profiles" on public.profiles for select using (public.is_member());
drop policy if exists "rename yourself" on public.profiles;
create policy "rename yourself" on public.profiles for update using (id = auth.uid())
  with check (id = auth.uid() and is_admin = (select p.is_admin from public.profiles p where p.id = auth.uid()));

drop policy if exists "members read settings" on public.settings;
create policy "members read settings" on public.settings for select using (public.is_member());
drop policy if exists "admin changes settings" on public.settings;
create policy "admin changes settings" on public.settings for update using (public.is_admin());

drop policy if exists "members read ratings" on public.ratings;
create policy "members read ratings" on public.ratings for select using (public.is_member());
drop policy if exists "members add ratings" on public.ratings;
create policy "members add ratings" on public.ratings for insert with check (public.is_member() and user_id = auth.uid());
drop policy if exists "edit own ratings" on public.ratings;
create policy "edit own ratings" on public.ratings for update using (user_id = auth.uid() or public.is_admin())
  with check (user_id = auth.uid() or public.is_admin());
drop policy if exists "delete own ratings" on public.ratings;
create policy "delete own ratings" on public.ratings for delete using (user_id = auth.uid() or public.is_admin());

drop policy if exists "members read notes" on public.notes;
create policy "members read notes" on public.notes for select using (public.is_member());
drop policy if exists "members add notes" on public.notes;
create policy "members add notes" on public.notes for insert with check (public.is_member() and user_id = auth.uid());
drop policy if exists "delete own notes" on public.notes;
create policy "delete own notes" on public.notes for delete using (user_id = auth.uid() or public.is_admin());

-- ---------- live updates ----------
do $$ begin
  begin alter publication supabase_realtime add table public.ratings; exception when duplicate_object then null; end;
  begin alter publication supabase_realtime add table public.notes; exception when duplicate_object then null; end;
  begin alter publication supabase_realtime add table public.settings; exception when duplicate_object then null; end;
end $$;

-- ---------- your crew code (change it!) ----------
insert into public.crew_secret (id, code) values (1, 'CHANGE-ME-puff-puff-pass')
on conflict (id) do update set code = excluded.code;
