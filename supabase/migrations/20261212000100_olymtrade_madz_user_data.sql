create table public.user_watchlist (
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  symbol text not null check (symbol in ('EURUSD', 'GBPUSD', 'USDJPY', 'BTCUSD', 'XAUUSD', 'AUDUSD')),
  created_at timestamptz not null default now(),
  primary key (user_id, symbol)
);

create table public.signal_history (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  symbol text not null check (symbol in ('EURUSD', 'GBPUSD', 'USDJPY', 'BTCUSD', 'XAUUSD', 'AUDUSD')),
  direction text not null check (direction in ('up', 'down', 'hold')),
  score smallint not null check (score between 0 and 100),
  timeframe text not null check (timeframe in ('1m', '5m', '15m', '1h', '4h')),
  source text not null check (source in ('demo', 'live')),
  created_at timestamptz not null default now()
);

alter table public.user_watchlist enable row level security;
alter table public.signal_history enable row level security;

create policy "Users manage their own watchlist" on public.user_watchlist
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy "Users manage their own signal history" on public.signal_history
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

grant select, insert, update, delete on public.user_watchlist to authenticated;
grant select, insert, update, delete on public.signal_history to authenticated;
