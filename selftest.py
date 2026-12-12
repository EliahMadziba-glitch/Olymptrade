"""
Offline self-test — no Telegram, no account, no money.

Runs the full trading engine against the simulated (demo) broker so you can
verify the install works before touching Telegram or real funds.

Usage:
    python selftest.py            # ~45 seconds, fast candles
    python selftest.py --long     # ~3 minutes, more trades
"""
import argparse
import asyncio
import random
import sys

from config import Settings
from connectors import DemoConnector
from strategy import MIN_CANDLES, get_signal
from trader import Trader


def check_strategies():
    up = [1.10 + i * 0.0002 for i in range(70)]
    down = [1.10 - i * 0.0002 for i in range(70)]
    mk = lambda xs: [{"open": x, "high": x, "low": x, "close": x} for x in xs]
    expected = {"rsi": ("DOWN", "UP"), "ema": ("UP", "DOWN"), "trend": ("UP", "DOWN")}
    ok = True
    for name, (want_up, want_down) in expected.items():
        got_up, got_down = get_signal(name, mk(up)), get_signal(name, mk(down))
        status = "✅" if (got_up == want_up and got_down == want_down) else "❌"
        print(f"  {status} {name:6s} uptrend->{got_up}  downtrend->{got_down}")
        ok &= status == "✅"
    return ok


async def run_engine(strategy: str, seconds: int):
    s = Settings()
    s.strategy = strategy
    s.candle_seconds = 1
    s.expiry = 2
    s.amount = 1.0
    s.max_trades = 3

    async def notify(text):
        print("   " + text.replace("\n", " | "))

    conn = DemoConnector()
    trader = Trader(conn, s, notify)
    print(f"\n▶️  {strategy.upper()} on demo broker "
          f"(needs {MIN_CANDLES[strategy]} candles)")
    await trader.start()
    for _ in range(seconds * 2):
        if not trader.running:
            break
        await asyncio.sleep(0.5)
    if trader.running:
        await trader.stop("self-test finished")
    print(f"   Result: {trader.stats_text()}")
    print(f"   Candles built: {len(trader.candles)}")
    return trader.trades > 0


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--long", action="store_true", help="run longer for more trades")
    args = ap.parse_args()
    random.seed(42)

    print("1) Strategy sanity checks:")
    if not check_strategies():
        print("\n❌ strategy check failed")
        return 1

    print("\n2) End-to-end engine test (demo broker):")
    seconds = 150 if args.long else 90
    ok = await run_engine("ema", seconds)
    if not ok:
        print("\n❌ engine placed no trades — try: python selftest.py --long")
        return 1

    print("\n✅ All checks passed. The bot is ready — add TELEGRAM_BOT_TOKEN to "
          ".env and run: python bot.py")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
