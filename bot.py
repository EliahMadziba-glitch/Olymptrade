"""
Pocket Options Telegram trading bot.

Run:  python bot.py

Commands (send them to your bot in Telegram):
  /start     - help
  /connect   - connect the broker (demo by default)
  /run       - start trading
  /stop      - stop trading
  /status    - balance, stats, settings
  /settings  - show all settings
  /set <key> <value> - change a setting (amount, asset, strategy, expiry, ...)
  /demo      - switch to demo (paper) mode
  /live      - switch to LIVE mode (asks for confirmation)
  /logs      - tail the log file
"""
import logging
import os
from logging.handlers import RotatingFileHandler

from telegram import BotCommand, Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

import config
from config import settings
from connectors import DemoConnector, PocketOptionsConnector
from trader import Trader

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("bot")
os.makedirs("logs", exist_ok=True)
fh = RotatingFileHandler("logs/bot.log", maxBytes=1_000_000, backupCount=2)
fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
logging.getLogger().addHandler(fh)

HELP = (
    "*Pocket Options Trading Bot*\n\n"
    "/connect – connect broker (demo by default)\n"
    "/run – start trading\n"
    "/stop – stop trading\n"
    "/status – balance & stats\n"
    "/settings – show settings\n"
    "/set <key> <value> – change a setting\n"
    "   keys: amount, asset, strategy (rsi/ema/trend), expiry, candle,\n"
    "         stoploss, takeprofit, maxtrades, martingale (on/off)\n"
    "/demo – paper-trade mode (no money)\n"
    "/live – switch to LIVE money\n"
    "/logs – recent log lines\n"
    "/id – show your Telegram ID\n\n"
    "*Quick start:* /connect → /run → /status\n\n"
    "⚠️ *Risk warning:* binary options are very high risk. Most traders lose "
    "money. Start in DEMO mode. Never trade money you cannot afford to lose."
)

# Per-chat state -------------------------------------------------------------
# One bot process = one connected broker + one trader per chat (kept simple:
# a single global trader, since the bot is meant for one owner).
_state = {"connector": None, "trader": None, "chat_id": None}


def _authorized(update: Update) -> bool:
    if not config.ALLOWED_USER_IDS:
        return True  # open bot (fine for private testing; lock it down for real use)
    user = update.effective_user
    return bool(user and user.id in config.ALLOWED_USER_IDS)


async def _deny(update: Update) -> bool:
    """True if this user may NOT use the bot; tells them their own ID if so."""
    if _authorized(update):
        return False
    user = update.effective_user
    log.warning("Unauthorized access from %s", user)
    try:
        await update.effective_message.reply_text(
            f"⛔ This bot is locked to its owner.\n\n"
            f"Your Telegram ID is {user.id} — if you own this bot, run:\n"
            f"python setup_bot.py --user-id {user.id}\n"
            f"(or add ALLOWED_USER_ID={user.id} to .env) and restart the bot."
        )
    except Exception:
        pass
    return True


async def notify(text: str):
    """Send a message from the trading engine to the owner's chat."""
    chat_id = _state.get("chat_id")
    if not chat_id:
        log.info("notify (no chat): %s", text.replace("\n", " | "))
        return
    try:
        await _state["app"].bot.send_message(chat_id, text)
    except Exception as exc:
        log.warning("notify failed: %s", exc)


# --- Handlers ---------------------------------------------------------------
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    _state["chat_id"] = update.effective_chat.id
    await update.message.reply_text(HELP, parse_mode=ParseMode.MARKDOWN)


async def cmd_id(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    await update.message.reply_text(
        f"Your Telegram ID: `{u.id}`\n"
        f"Username: @{u.username or 'none'}",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_connect(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    _state["chat_id"] = update.effective_chat.id
    if _state["connector"]:
        await update.message.reply_text("Already connected. Use /run to trade.")
        return

    if settings.demo_mode:
        conn = DemoConnector()
        await update.message.reply_text("🧪 Connecting to DEMO broker…")
    else:
        if not config.POCKET_EMAIL or not config.POCKET_PASSWORD:
            await update.message.reply_text(
                "❌ Live mode needs POCKET_EMAIL and POCKET_PASSWORD in .env"
            )
            return
        await update.message.reply_text(
            "🔴 Launching Pocket Options browser — first login can take ~30s…"
        )
        conn = PocketOptionsConnector(
            email=config.POCKET_EMAIL,
            password=config.POCKET_PASSWORD,
            url=config.POCKET_URL,
            use_demo_account=config.POCKET_USE_DEMO_ACCOUNT,
            headless=config.HEADLESS,
        )

    try:
        await conn.connect()
        bal = await conn.get_balance()
    except Exception as exc:
        await update.message.reply_text(f"❌ Connection failed: {exc}")
        return

    _state["connector"] = conn
    _state["trader"] = Trader(conn, settings, notify)
    mode = "🧪 DEMO" if settings.demo_mode else "🔴 LIVE"
    await update.message.reply_text(
        f"✅ Connected ({mode}). Balance: ${bal:.2f}\nUse /run to start trading."
    )


async def cmd_run(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    _state["chat_id"] = update.effective_chat.id
    if not _state["trader"]:
        await update.message.reply_text("Connect first with /connect")
        return
    if _state["trader"].running:
        await update.message.reply_text("Already running. Use /status or /stop.")
        return
    await update.message.reply_text("Starting…")
    await _state["trader"].start()


async def cmd_stop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    if not _state["trader"] or not _state["trader"].running:
        await update.message.reply_text("Not running.")
        return
    await update.message.reply_text("Stopping…")
    await _state["trader"].stop("Stopped by user")


async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    if not _state["connector"]:
        await update.message.reply_text("Not connected. Use /connect first.")
        return
    try:
        bal = await _state["connector"].get_balance()
        price = await _state["connector"].get_price()
    except Exception as exc:
        await update.message.reply_text(f"Status error: {exc}")
        return
    t = _state["trader"]
    running = "🟢 running" if t and t.running else "⚪ stopped"
    last = t.last_signal if t and t.last_signal else "none"
    body = (
        f"*Status* ({running})\n"
        f"Balance: ${bal:.2f}\n"
        f"Price {settings.asset}: {price}\n"
        f"Last signal: {last}\n"
    )
    if t:
        body += f"{t.stats_text()}\n"
    body += f"\nMode: {'🧪 DEMO' if settings.demo_mode else '🔴 LIVE'}"
    await update.message.reply_text(body, parse_mode=ParseMode.MARKDOWN)


async def cmd_settings(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    await update.message.reply_text(f"*Settings*\n{settings.summary()}",
                                    parse_mode=ParseMode.MARKDOWN)


async def cmd_set(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    if len(ctx.args) < 2:
        await update.message.reply_text(
            "Usage: /set <key> <value>\nExample: /set amount 0.5"
        )
        return
    key = ctx.args[0].lower()
    val = " ".join(ctx.args[1:]).strip()
    on = lambda v: v.lower() in ("1", "true", "yes", "on")
    try:
        if key == "amount":
            settings.amount = float(val)
            await update.message.reply_text(f"Amount set to ${settings.amount:.2f}")
        elif key == "asset":
            settings.asset = val.upper()
            await update.message.reply_text(f"Asset set to {settings.asset}")
        elif key == "strategy":
            if val.lower() not in ("rsi", "ema", "trend"):
                await update.message.reply_text("Strategy must be rsi, ema, or trend.")
                return
            settings.strategy = val.lower()
            await update.message.reply_text(f"Strategy set to {settings.strategy}")
        elif key in ("expiry", "candle"):
            n = int(val)
            if key == "expiry":
                settings.expiry = n
            else:
                settings.candle_seconds = n
            await update.message.reply_text(
                f"{key} set to {n}s"
            )
        elif key == "stoploss":
            settings.stop_loss = float(val)
            await update.message.reply_text(f"Stop-loss set to ${settings.stop_loss:.2f}")
        elif key == "takeprofit":
            settings.take_profit = float(val)
            await update.message.reply_text(f"Take-profit set to ${settings.take_profit:.2f}")
        elif key == "maxtrades":
            settings.max_trades = int(val)
            await update.message.reply_text(
                f"Max trades set to {settings.max_trades or 'unlimited'}"
            )
        elif key == "martingale":
            settings.martingale = on(val)
            await update.message.reply_text(
                f"Martingale {'ON ⚠️ (very risky)' if settings.martingale else 'off'}"
            )
        else:
            await update.message.reply_text(f"Unknown key: {key}")
    except ValueError:
        await update.message.reply_text(f"Invalid value for {key}: {val!r}")


async def cmd_demo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    if _state["trader"] and _state["trader"].running:
        await update.message.reply_text("Stop trading first with /stop.")
        return
    settings.demo_mode = True
    await _reset_connector()
    await update.message.reply_text("🧪 Switched to DEMO mode. Reconnect with /connect.")


async def cmd_live(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    if _state["trader"] and _state["trader"].running:
        await update.message.reply_text("Stop trading first with /stop.")
        return
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("Yes, use real money", callback_data="go_live"),
        InlineKeyboardButton("Cancel", callback_data="cancel"),
    ]])
    await update.message.reply_text(
        "⚠️ *LIVE mode uses real money.* Binary options are very risky and most"
        " traders lose. Continue?",
        parse_mode=ParseMode.MARKDOWN, reply_markup=kb,
    )


async def on_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "go_live":
        settings.demo_mode = False
        await _reset_connector()
        await q.edit_message_text(
            "🔴 Switched to LIVE mode. Reconnect with /connect and fund your account."
        )
    else:
        await q.edit_message_text("Cancelled — staying in DEMO mode.")


async def _reset_connector():
    if _state["connector"]:
        try:
            await _state["connector"].close()
        except Exception:
            pass
    _state["connector"] = None
    _state["trader"] = None


async def cmd_logs(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if await _deny(update):
        return
    try:
        with open("logs/bot.log", "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()[-30:]
        await update.message.reply_text("```\n" + "".join(lines)[-3500:] + "\n```",
                                         parse_mode=ParseMode.MARKDOWN)
    except FileNotFoundError:
        await update.message.reply_text("No log file yet.")


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    log.exception("Handler error", exc_info=ctx.error)
    if isinstance(update, Update) and update.effective_chat:
        try:
            await ctx.bot.send_message(update.effective_chat.id, f"⚠️ Error: {ctx.error}")
        except Exception:
            pass


async def _register_commands(app):
    """Show a command menu in Telegram's UI (the ☰ button)."""
    try:
        await app.bot.set_my_commands([
            BotCommand("start", "Help & risk warning"),
            BotCommand("connect", "Connect the broker (demo by default)"),
            BotCommand("run", "Start trading"),
            BotCommand("stop", "Stop trading"),
            BotCommand("status", "Balance, price & stats"),
            BotCommand("settings", "Show current settings"),
            BotCommand("set", "Change a setting, e.g. /set amount 0.5"),
            BotCommand("demo", "Paper-trading mode"),
            BotCommand("live", "Switch to live money"),
            BotCommand("id", "Show your Telegram ID"),
            BotCommand("logs", "Recent log lines"),
        ])
        log.info("Command menu registered")
    except Exception as exc:
        log.warning("Could not set command menu: %s", exc)


def main():
    if not config.TELEGRAM_BOT_TOKEN:
        raise SystemExit(
            "TELEGRAM_BOT_TOKEN is not set.\n"
            "1) Talk to @BotFather, send /newbot, copy the token.\n"
            "2) Put it in .env as TELEGRAM_BOT_TOKEN=123:abc\n"
        )
    app = (Application.builder()
           .token(config.TELEGRAM_BOT_TOKEN)
           .post_init(_register_commands)
           .build())
    _state["app"] = app

    handlers = [
        ("start", cmd_start), ("help", cmd_start), ("id", cmd_id),
        ("connect", cmd_connect), ("run", cmd_run),
        ("stop", cmd_stop), ("status", cmd_status), ("settings", cmd_settings),
        ("set", cmd_set), ("demo", cmd_demo), ("live", cmd_live), ("logs", cmd_logs),
    ]
    for name, fn in handlers:
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_error_handler(on_error)

    log.info("Bot starting (demo=%s)", settings.demo_mode)
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
