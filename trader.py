"""
Trading engine.

Loop:
  1. Sample the live price every ~1s and build candles of `candle_seconds`.
  2. When a candle closes, run the selected strategy on recent candles.
  3. If there's a signal, place a trade and wait for it to expire.
  4. Compare balance before/after to score WIN / LOSS / DRAW.
  5. Notify Telegram, update stats, enforce stop-loss / take-profit /
     max-trades / martingale rules.

Works with any connector that implements the interface in connectors.py
(DemoConnector or PocketOptionsConnector).
"""
import asyncio
import time

from strategy import MIN_CANDLES, get_signal


class Trader:
    def __init__(self, connector, settings, notify):
        self.connector = connector
        self.settings = settings
        self.notify = notify  # async callable(text: str)

        self.running = False
        self._task = None
        self._settle_tasks = set()
        self._pending_trade = False
        self._stop_event = asyncio.Event()

        # Stats
        self.trades = 0
        self.wins = 0
        self.losses = 0
        self.draws = 0
        self.pnl = 0.0
        self.start_balance = None
        self.current_amount = settings.amount
        self.candles = []
        self.last_signal = None

    # --- lifecycle ------------------------------------------------------------
    async def start(self):
        if self.running:
            return
        self.running = True
        self._stop_event.clear()
        self.current_amount = self.settings.amount
        self.trades = self.wins = self.losses = self.draws = 0
        self.pnl = 0.0
        self.candles = []
        await self.connector.connect()
        await self.connector.set_asset(self.settings.asset)
        self.start_balance = await self.connector.get_balance()
        self._task = asyncio.create_task(self._run())
        await self.notify(
            f"▶️ Trading started ({'🧪 DEMO' if self.settings.demo_mode else '🔴 LIVE'})\n"
            f"Asset: {self.settings.asset} | Strategy: {self.settings.strategy.upper()}\n"
            f"Amount: ${self.current_amount:.2f} | Expiry: {self.settings.expiry}s\n"
            f"Starting balance: ${self.start_balance:.2f}\n"
            f"⏳ Warming up: needs {MIN_CANDLES.get(self.settings.strategy, 16)} "
            f"candles ({self.settings.candle_seconds}s each) before the first signal."
        )

    async def stop(self, reason: str = "Stopped by user"):
        if not self.running:
            return
        self._stop_event.set()
        # Cancel in-flight settlements, but never the one that called us
        # (stop-loss/take-profit fire from inside a settlement task).
        current = asyncio.current_task()
        for t in list(self._settle_tasks):
            if t is not current:
                t.cancel()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
        self.running = False
        await self.connector.close()
        await self.notify(f"⏹ {reason}\n{self.stats_text()}")

    # --- main loop --------------------------------------------------------------
    async def _run(self):
        """Sample the price and build candles aligned to wall-clock buckets."""
        s = self.settings
        # Ticks per candle ~8, sampled between 0.2s and 1s apart.
        tick = max(0.2, min(1.0, s.candle_seconds / 8))
        candle = None
        bucket = None

        while not self._stop_event.is_set():
            try:
                now = time.time()
                b = int(now // max(1, s.candle_seconds))
                price = await self.connector.get_price()

                if candle is None:
                    bucket = b
                    candle = {"open": price, "high": price, "low": price, "close": price}
                elif b != bucket:
                    # Bucket boundary: the tick before it closes the old candle.
                    self.candles.append(candle)
                    self.candles = self.candles[-200:]
                    bucket = b
                    candle = {"open": price, "high": price, "low": price, "close": price}
                    await self._on_candle_close()
                else:
                    candle["high"] = max(candle["high"], price)
                    candle["low"] = min(candle["low"], price)
                    candle["close"] = price
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # keep the loop alive on transient errors
                await self.notify(f"⚠️ Error: {exc}")
                await asyncio.sleep(5)
            await asyncio.sleep(tick)

    async def _on_candle_close(self):
        s = self.settings
        if self._pending_trade:
            return  # wait for the current trade to settle first
        if s.max_trades and self.trades >= s.max_trades:
            await self.stop("Max trades reached")
            return

        signal = get_signal(s.strategy, self.candles)
        self.last_signal = signal
        if signal is None:
            return

        amount = self.current_amount
        balance_before = await self.connector.get_balance()
        await self.connector.place_trade(signal, amount, s.expiry)
        self.trades += 1
        self._pending_trade = True
        await self.notify(
            f"📈 Trade #{self.trades}: {signal} ${amount:.2f} on {s.asset} "
            f"(expires in {s.expiry}s)"
        )

        # Settle in the background so price sampling (and /stop) keep working.
        task = asyncio.create_task(self._settle(balance_before, amount, signal))
        self._settle_tasks.add(task)
        task.add_done_callback(self._settle_tasks.discard)

    async def _settle(self, balance_before: float, amount: float, signal: str):
        s = self.settings
        try:
            await asyncio.sleep(s.expiry + 2)
            balance_after = await self.connector.get_balance()
            diff = round(balance_after - balance_before, 2)

            if diff > 0:
                result, self.wins = "✅ WIN", self.wins + 1
            elif diff < 0:
                result, self.losses = "❌ LOSS", self.losses + 1
            else:
                result, self.draws = "➖ DRAW", self.draws + 1
            self.pnl = round(self.pnl + diff, 2)

            # Martingale: double the stake after a loss (⚠️ very risky).
            if s.martingale and diff < 0:
                self.current_amount = min(amount * 2, s.amount * 16)
            else:
                self.current_amount = s.amount

            await self.notify(f"{result} ${diff:+.2f} | Session P/L: ${self.pnl:+.2f}")

            # Risk limits.
            if s.stop_loss and self.pnl <= -s.stop_loss:
                await self.stop("🛑 Stop-loss hit")
            elif s.take_profit and self.pnl >= s.take_profit:
                await self.stop("🎯 Take-profit hit")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await self.notify(f"⚠️ Settlement error: {exc}")
        finally:
            self._pending_trade = False

    # --- reporting --------------------------------------------------------------
    def stats_text(self) -> str:
        total = self.wins + self.losses
        win_rate = (self.wins / total * 100) if total else 0.0
        return (
            f"Trades: {self.trades} (W{self.wins}/L{self.losses}/D{self.draws})\n"
            f"Win rate: {win_rate:.0f}% | Session P/L: ${self.pnl:+.2f}"
        )
