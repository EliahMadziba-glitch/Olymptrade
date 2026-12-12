create index signal_history_user_created_idx
  on public.signal_history (user_id, created_at desc);
