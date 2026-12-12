# Olymtrade Madz — Signal Lab

Responsive educational dashboard with Supabase-backed accounts, watchlists, and signal history. The UI starts in simulated demo mode; this app never places Olymptrade orders.

## Run locally

```sh
python3 -m pip install -r requirements.txt
SUPABASE_URL=https://<project-ref>.supabase.co SUPABASE_PUBLISHABLE_KEY=<publishable-key> python3 server.py
```

The Supabase publishable key is designed for browser-facing use; row-level security protects user data. Never put a Supabase secret/service-role key or an Olymptrade access token in browser code, a committed env file, or chat.

## Supabase

The migration in `supabase/migrations/` creates `user_watchlist` and `signal_history` with row-level security scoped to the authenticated Supabase user. The site supports email/password sign-in and signup, stores only the user's watchlist and signal metadata, and does not store account/trade credentials or raw prices.

Runtime config is served by `/api/config` from `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. The Vercel function in `api/config.js` reads those project environment variables; the Python server has the equivalent local route.

## Vercel and live ticks

The Vercel build uses Vite to publish the static dashboard from `.deploy`; `/api/config` serves the public Supabase URL and publishable key from server environment variables. Run `npm install && npm run build` to produce the static bundle. Vercel's `/api/live` route proxies read-only snapshots from `LIVE_FEED_URL` when configured; otherwise the interface stays in demo mode.

The unofficial Olymptrade WebSocket feed is a separate, long-running read-only Python service (`server.py`). Deploy it as a persistent Docker web service using the included `Dockerfile` (not as a Vercel serverless function). Set `OLYMPTRADE_ACCESS_TOKEN` only in that worker host's private environment, then set Vercel's `LIVE_FEED_URL` to the worker's HTTPS origin. The worker exposes only `/api/live` quote snapshots; it does not send account, balance, or order requests. Do not put the broker token in Vercel's frontend config, browser code, or chat. Hosts that sleep or stop containers cannot provide uninterrupted ticks.

The protocol is reverse-engineered and may break or be restricted by platform terms. Without a live token and an always-on worker host, the site remains clearly labeled as demo data.

Signals are basic heuristics, not forecasts or financial advice. Verify prices and decisions independently.
