# Telegram walkthrough — from token to first trade

Everything you do **inside Telegram**, in order. Takes about 5 minutes.

---

## Part A — Get your bot on Telegram

### 1. Create the bot (or skip if you already have a token)

1. Open Telegram → search **@BotFather** (the one with the blue checkmark).
2. Press **Start**.
3. Send: `/newbot`
4. It asks for a **name** → type anything, e.g. `My Trade Bot`
5. It asks for a **username** → must end in `bot`, e.g. `eliah_trade_bot`
6. BotFather replies:

   ```
   Use this token to access the HTTP API:
   8123456789:AAHxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```

   That line **is your token**. Tap it to copy.

### 2. Revoke a token you shared anywhere

`/mybots` → select your bot → **API Token** → **Revoke current token**.
The old one dies instantly, a new one is shown. Use the new one.

### 3. Open your bot

Tap the link BotFather gives you (`t.me/your_bot_name`), then press **Start**.
An empty chat opens — normal, the bot isn't running yet.

---

## Part B — Start the bot on your computer

The bot program must be running before Telegram replies to anything.
In a terminal on your PC (or VPS):

```bash
git clone https://github.com/EliahMadziba-glitch/Olymptrade
cd Olymptrade
git checkout arena/9ef63907-olymptrade
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python setup_bot.py --token PASTE_YOUR_TOKEN_HERE
```

`setup_bot.py` prints:

```
✅ Token valid — bot: @eliah_trade_bot (My Trade Bot)

👉 Open Telegram, find your bot, and send it /start
   Listening for up to 120s…
```

**Now send `/start` to your bot in Telegram.** The script catches it and prints:

```
✅ Found you: Eliah (@eliahz), id=123456789
✅ Wrote .env
🔒 Bot locked to your Telegram ID (123456789).
```

If it times out, send `/start` again and re-run the command.

Then:

```bash
python selftest.py     # optional but recommended: proves the engine works
python bot.py
```

The terminal shows `Bot starting (demo=True)`. Leave it running — closing the
terminal stops the bot.

---

## Part C — Trade in Telegram

Type these in your bot's chat, one at a time.

| You send | Bot replies |
|---|---|
| `/start` | Command list + risk warning |
| `/connect` | `🧪 Connecting to DEMO broker…` → `✅ Connected (🧪 DEMO). Balance: $1000.00` |
| `/settings` | Current asset, strategy, stake, limits |
| `/set amount 1` | `Amount set to $1.00` |
| `/set candle 30` | Analysis candle size (30s is a good start) |
| `/set strategy ema` | `rsi`, `ema` or `trend` |
| `/set stoploss 10` | Auto-stop after losing $10 |
| `/run` | Starts trading — first signal needs warm-up (see below) |
| `/status` | Balance, price, last signal, win rate, P/L |
| `/stop` | Stops trading and closes the broker |

### What you'll see while it runs

```
📈 Trade #1: UP $1.00 on EUR/USD (expires in 60s)
✅ WIN $+0.80 | Session P/L: $+0.80
📈 Trade #2: DOWN $1.00 on EUR/USD (expires in 60s)
❌ LOSS $-1.00 | Session P/L: $-0.20
```

### It looks quiet at first — that's the warm-up

Indicators need history before the first trade:

| Strategy | Candles needed | At 30s candles |
|---|---|---|
| `rsi` | 16 | ~8 minutes |
| `ema` | 23 | ~12 minutes |
| `trend` | 53 | ~27 minutes |

The `/run` message tells you how many candles it's waiting for. Silence before
then is normal.

---

## Part D — Going live (only when you're ready)

1. Edit `.env` on your computer:
   ```env
   POCKET_EMAIL=your@email.com
   POCKET_PASSWORD=your-password
   POCKET_USE_DEMO_ACCOUNT=true    # start on Pocket Options' own demo account
   HEADLESS=false                  # watch the browser trade
   ```
2. Install the browser once: `playwright install chromium`
3. Restart `python bot.py`
4. In Telegram: `/live` → tap **Yes, use real money** → `/connect` → `/run`

A Chromium window opens and logs in. Watch the first connection: if it stalls at
login or never finds the Up/Down buttons, the site layout changed — the
selectors are at the top of `PocketOptionsConnector` in `connectors.py`.

---

## Common Telegram problems

| Problem | Fix |
|---|---|
| Bot never replies | Is `python bot.py` still running? Check the terminal. |
| `⛔ This bot is locked to its owner` | The message shows your ID — run `python setup_bot.py --user-id <that id>` and restart |
| `💬 Conflict: terminated by other getUpdates` | The bot is running twice, or `setup_bot.py` is still listening. Close the other one. |
| `❌ Connection failed: Playwright is not installed` | `pip install playwright && playwright install chromium` |
| Bot replies in Telegram, but trading never starts | You skipped `/connect`, or you're inside warm-up — check `/status` |
| Nothing happens after `/run` for a long time | Increase candle size or switch to `/set strategy ema` and wait for warm-up |
| Bot dies when you close the laptop | Run it on a VPS or with `nohup python bot.py &` (see README) |

## Keep it running 24/7

On a small VPS, either:

```bash
docker build -t olymptrade .
docker run -d --name olymptrade --env-file .env --restart unless-stopped olymptrade
```

or the systemd unit in `README.md`. Vercel/serverless will **not** work — the bot
needs a long-lived process and a real browser.

---

⚠️ Binary options are extremely high risk and most retail traders lose money.
Automated trading may also breach Pocket Options' terms. Start in demo, keep
stakes small, and never trade money you can't afford to lose.
