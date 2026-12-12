# Olymptrade — Pocket Options Telegram Trading Bot

A Telegram bot that trades **Pocket Options** binary options on your behalf:
it watches the price, runs an indicator strategy, places Up/Down trades, and
messages you every result.

It ships with a **safe demo (paper-trading) mode** that works with no account
and no money, so you can test the whole thing first.

> ## ⚠️ Read this first
> * **Binary options are extremely high risk.** Regulators across the EU, UK,
>   US, Canada and others have banned or restricted them for retail traders,
>   and the large majority of retail accounts lose money.
> * **Pocket Options has no official public API.** Bots like this one (and the
>   ones you see advertised) drive the website through a real browser
>   (Playwright). This means it is *fragile* — if Pocket Options changes its
>   pages, selectors need updating.
> * **Automated trading may violate Pocket Options' Terms of Service** and can
>   get your account restricted. You use this at your own risk.
> * Never trade money you cannot afford to lose. No strategy here guarantees
>   profit — these are classic textbook indicators, not an edge.

---

## How it works

```
price sampler ──▶ candles ──▶ strategy (RSI / EMA / trend) ──▶ Up/Down trade
      ▲                                                              │
      └──────────────  settlement & P/L ◀── broker connector ◀────────┘
                                                    │
                                          Telegram notifications
```

| File | Purpose |
|---|---|
| `bot.py` | Telegram bot + all `/commands` |
| `trader.py` | Trading engine (candles, signals, settlement, risk limits) |
| `strategy.py` | RSI, EMA-cross and trend strategies |
| `connectors.py` | `DemoConnector` (fake money) and `PocketOptionsConnector` (Playwright) |
| `config.py` | Settings loaded from `.env`, changeable live from Telegram |
| `setup_bot.py` | One-command config: verifies token, writes `.env`, finds your Telegram ID |
| `selftest.py` | Offline test — verifies everything without Telegram or money |
| `TELEGRAM_SETUP.md` | Step-by-step Telegram walkthrough (start here) |

---

> **New to Telegram bots?** Follow [`TELEGRAM_SETUP.md`](TELEGRAM_SETUP.md) — it walks through every tap.

## Zero-to-running: one command

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/EliahMadziba-glitch/Olymptrade/arena/9ef63907-olymptrade/bootstrap.sh) YOUR_TOKEN
```

Clones the repo, installs everything, saves the token, captures your Telegram ID
(send `/start` when it asks) and launches the bot. Or, if you already cloned:

```bash
bash bootstrap.sh YOUR_TOKEN
```

## 1. Create your Telegram bot (2 minutes)

1. Open Telegram, search for **@BotFather**, start a chat.
2. Send `/newbot`, choose a name (e.g. *My Olymptrade Bot*) and a username
   ending in `bot` (e.g. `my_olymptrade_bot`).
3. BotFather replies with a token like `8123456789:AAH...`. Copy it.
4. Get **your** numeric Telegram ID from **@userinfobot** (send it any message).

## 2. Install

```bash
git clone <this repo> && cd Olymptrade
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium        # only needed for LIVE mode
```

## 3. Configure

### Fastest way — one command

```bash
python setup_bot.py --token 8123456789:AAH...
```

It verifies the token with Telegram, writes `.env`, then asks you to send
`/start` to your bot and automatically locks the bot to your Telegram ID.
You can also pass it directly:

```bash
python setup_bot.py --token 8123456789:AAH... --user-id 123456789
```

### Manual way

```bash
cp .env.example .env
```

Edit `.env`:

```env
TELEGRAM_BOT_TOKEN=8123456789:AAH...      # from BotFather
ALLOWED_USER_ID=123456789                 # your ID from @userinfobot
```

Either way, that is all that is needed for **demo mode**. Pocket Options
credentials are only used in live mode (see step 6). `.env` is git-ignored and
created with owner-only permissions — never commit or share it.

## 4. Test without risking anything

```bash
python selftest.py
```

You should see strategy checks pass and a few simulated trades with WIN/LOSS
results. This proves the engine, candles and settlement all work.

## 5. Run the bot

```bash
python bot.py
```

In Telegram, message your bot:

| Command | What it does |
|---|---|
| `/start` | Help + risk warning |
| `/connect` | Connect the broker (demo by default) |
| `/run` | Start trading |
| `/stop` | Stop trading |
| `/status` | Balance, price, last signal, win rate, P/L |
| `/settings` | Show all current settings |
| `/set amount 0.5` | Change stake per trade |
| `/set asset GBP/USD` | Change asset |
| `/set strategy ema` | `rsi`, `ema` or `trend` |
| `/set expiry 120` | Trade duration in seconds |
| `/set candle 60` | Analysis candle size in seconds |
| `/set stoploss 10` | Stop after losing $10 (0 = off) |
| `/set takeprofit 20` | Stop after making $20 (0 = off) |
| `/set maxtrades 5` | Stop after 5 trades (0 = unlimited) |
| `/set martingale on` | Double stake after a loss ⚠️ |
| `/demo` / `/live` | Switch mode (`/live` asks for confirmation) |
| `/logs` | Last 30 log lines |
| `/id` | Show your Telegram ID |

Typical first session: `/connect` → `/set candle 30` → `/run`, watch the
signals in demo, then `/stop`.

## 6. Going live (optional, and risky)

1. Add your credentials to `.env`:
   ```env
   POCKET_EMAIL=you@example.com
   POCKET_PASSWORD=your-password
   POCKET_USE_DEMO_ACCOUNT=true    # start on Pocket Options' own demo account
   HEADLESS=false                  # false = watch the browser trade
   ```
2. `pip install -r requirements.txt && playwright install chromium`
3. Start the bot, send `/live`, confirm, then `/connect` and `/run`.

**The first live connection opens a Chromium window and logs in.** Watch it:
if it stops at the login page or can't find the Up/Down buttons, the site
layout has changed. All selectors live at the top of `PocketOptionsConnector`
in `connectors.py` — update them there.

Keep `POCKET_USE_DEMO_ACCOUNT=true` until you've watched it work for a while.

---

## Strategies

| Name | Logic | Best for |
|---|---|---|
| `rsi` | RSI(14) ≤ 30 → **UP**, ≥ 70 → **DOWN** (mean reversion) | ranging markets |
| `ema` | EMA(9) above EMA(21) → **UP**, below → **DOWN** (trend) | trending markets |
| `trend` | Price vs EMA(50) + 3-candle momentum confirmation | strong trends |

The bot needs history before its first trade — roughly
`strategy minimum × candle seconds`:

* `rsi` → 16 candles (8 min at 30s candles)
* `ema` → 23 candles (~12 min)
* `trend` → 53 candles (~27 min)

The `/run` message tells you the warm-up count for the chosen strategy.

## Running 24/7 on a VPS

The bot needs a **long-running process with a real browser**, so use a small
VPS, Railway/Fly.io, a Raspberry Pi, or your own PC. Serverless hosts such as
**Vercel cannot run this** — functions time out after seconds and can't keep a
Chromium session or an open trade loop alive.

```bash
# Docker (headless browser included)
docker build -t olymptrade .
docker run -d --name olymptrade --env-file .env --restart unless-stopped olymptrade
```

Or with systemd:

```ini
# /etc/systemd/system/olymptrade.service
[Unit]
Description=Olymptrade Telegram bot
After=network-online.target

[Service]
WorkingDirectory=/opt/Olymptrade
ExecStart=/opt/Olymptrade/.venv/bin/python bot.py
Restart=always
User=olymptrade

[Install]
WantedBy=multi-user.target
```

For live mode on a server keep `HEADLESS=true` (or run under `xvfb-run`).

## Troubleshooting

| Problem | Fix |
|---|---|
| `TELEGRAM_BOT_TOKEN is not set` | Run `python setup_bot.py --token <token>` |
| `Cannot reach Telegram` | No internet, firewall, or a blocked network — try another connection |
| Bot ignores you | Add your ID to `ALLOWED_USER_ID`, restart |
| `Playwright is not installed` | `pip install playwright && playwright install chromium` |
| Live connect hangs / no Up-Down buttons | Selectors changed — edit them in `connectors.py`; try `HEADLESS=false` to watch |
| `Could not read price` | Same cause: page layout/selectors |
| No trades in demo | Normal at first (warm-up), or your candle size is large. Try `python selftest.py --long` |
| Chromium missing libraries on Linux | `playwright install-deps chromium` |

## Extending

Add a strategy in `strategy.py`:

```python
def macd_signal(candles, ...):
    ...            # return "UP", "DOWN" or None

STRATEGIES["macd"] = macd_signal
MIN_CANDLES["macd"] = 40
```

Then allow it in `bot.py`'s `/set strategy` validation and use
`/set strategy macd`.

## Disclaimer

This software is provided for educational purposes. Trading binary options
carries a high risk of losing all your capital. The author is not a financial
advisor and accepts no liability for any losses. Check the legality of binary
options and automated trading in your jurisdiction, and the broker's terms,
before using this.

## Option: run it on GitHub Actions (no server needed)

The repo includes `.github/workflows/bot.yml`, which runs the bot on GitHub's
servers in 6-hour blocks and restarts it on a schedule. Job logs are visible to
anyone with the link, so only the token stays private — never commit or echo it.

1. **Settings → Secrets and variables → Actions → New repository secret**
   * `TELEGRAM_BOT_TOKEN` — your token from BotFather
   * `ALLOWED_USER_ID` — your numeric ID (send `/id` to the bot to learn it)
2. **Actions → Telegram bot → Run workflow.**
3. Message your bot in Telegram: `/connect` → `/run`.

Limits to know: each run lasts at most ~5h50m, restarts are scheduled every 6h
(GitHub can delay them a few minutes), and trading state (open trade, stats) is
lost between runs. For true 24/7, use a VPS or your own machine. Live mode needs
`playwright install chromium` added to the workflow, so demo mode is best here.
