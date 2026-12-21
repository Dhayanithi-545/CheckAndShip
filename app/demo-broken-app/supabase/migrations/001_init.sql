-- Check&Ship demo app: a tiny notes + orders app, BROKEN ON PURPOSE.
-- Never use this in a real project. Each "HOLE" comment marks a known finding.

create table public.profiles (
  id uuid primary key references auth.users (id),
  full_name text,
  phone text
);
alter table public.profiles enable row level security;
-- HOLE 1: any logged-in user can read every profile (names + phone numbers).
create policy "profiles readable" on public.profiles
  for select using (auth.role() = 'authenticated');
create policy "own profile update" on public.profiles
  for update using (auth.uid() = id);

create table public.notes (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users (id),
  body text
);
-- HOLE 2: RLS is never enabled on notes. Anyone with the public key can read and change them.

create table public.orders (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users (id),
  amount_cents int not null,
  card_last4 text
);
alter table public.orders enable row level security;
-- HOLE 3: "true" means everyone, even visitors who are not logged in.
create policy "orders readable" on public.orders
  for select using (true);
-- HOLE 4: users can insert orders for someone else (no ownership check).
create policy "orders insert" on public.orders
  for insert with check (true);

-- HOLE 5: runs as the table owner (bypasses RLS) and anyone can call it.
create function public.all_orders() returns setof public.orders
  language sql security definer as $$ select * from public.orders $$;

-- Expose the tables to the Data API, like most AI-built apps do.
-- (Since Oct 2026 Supabase no longer does this by default for new tables.)
grant select, insert, update, delete on public.profiles, public.notes, public.orders to anon, authenticated;

-- HOLE 6: invoice files are in a public bucket.
insert into storage.buckets (id, name, public) values ('invoices', 'invoices', true);
