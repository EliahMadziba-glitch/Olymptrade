"""
Central configuration for the Pocket Options Telegram trading bot.

Values come from a .env file (copy .env.example to .env and fill it in).
Runtime settings can also be changed live from Telegram while the bot runs.
"""
import os

from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# --- Secrets / accounts -------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

# Comma-separated Telegram user IDs allowed to control the bot.
# Get yours from @userinfobot. If left empty, ANYONE who finds the bot can use it.
ALLOWED_USER_IDS = {
    int(x) for x in os.getenv("ALLOWED_USER_ID", "").replace(";", ",").split(",")
    if x.strip().isdigit()
}

# Pocket Options login (only needed for LIVE mode; demo mode needs nothing).
POCKET_EMAIL = os.getenv("POCKET_EMAIL", "").strip()
POCKET_PASSWORD = os.getenv("POCKET_PASSWORD", "")

# Where the Pocket Options platform lives. Adjust if your region uses another URL.
POCKET_URL = os.getenv("POCKET_URL", "https://pocketoption.com/en/login/").strip()

# Start Pocket Options inside its demo (fake-money) account when possible.
POCKET_USE_DEMO_ACCOUNT = _env_bool("POCKET_USE_DEMO_ACCOUNT", True)

# Run the browser headless (no visible window). On a VPS you usually need True
# (or xvfb). On your own PC, False lets you watch the bot trade.
HEADLESS = _env_bool("HEADLESS", False)


class Settings:
    """Live, changeable trading settings (editable from Telegram)."""

    def __init__(self) -> None:
        self.amount: float = _env_float("TRADE_AMOUNT", 1.0)          # $ per trade
        self.asset: str = os.getenv("ASSET", "EUR/USD").strip()      # e.g. EUR/USD
        self.strategy: str = os.getenv("STRATEGY", "rsi").strip().lower()  # rsi|ema|trend
        self.expiry: int = _env_int("EXPIRY_SECONDS", 60)            # trade duration (s)
        self.candle_seconds: int = _env_int("CANDLE_SECONDS", 30)    # analysis candle size
        self.stop_loss: float = _env_float("STOP_LOSS", 0.0)         # $ ; 0 = off
        self.take_profit: float = _env_float("TAKE_PROFIT", 0.0)     # $ ; 0 = off
        self.max_trades: int = _env_int("MAX_TRADES", 0)             # 0 = unlimited
        self.martingale: bool = _env_bool("MARTINGALE", False)       # double stake after loss
        # Always boot in demo (paper) mode. Switch to LIVE from Telegram.
        self.demo_mode: bool = True

    def summary(self) -> str:
        return (
            f"Mode: {'🧪 DEMO' if self.demo_mode else '🔴 LIVE'}\n"
            f"Asset: {self.asset}\n"
            f"Strategy: {self.strategy.upper()}\n"
            f"Amount: ${self.amount:.2f} per trade\n"
            f"Expiry: {self.expiry}s | Candle: {self.candle_seconds}s\n"
            f"Stop-loss: {'off' if not self.stop_loss else f'${self.stop_loss:.2f}'}\n"
            f"Take-profit: {'off' if not self.take_profit else f'${self.take_profit:.2f}'}\n"
            f"Max trades: {'unlimited' if not self.max_trades else self.max_trades}\n"
            f"Martingale: {'ON ⚠️' if self.martingale else 'off'}"
        )


settings = Settings()
