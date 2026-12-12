"""
Broker connectors.

Two connectors share the same interface so the trading engine doesn't care
which one is active:

    await conn.connect()
    balance = await conn.get_balance()
    price   = await conn.get_price()
    await conn.set_asset("EUR/USD")
    await conn.place_trade("UP", amount=1.0, expiry=60)
    await conn.close()

1. DemoConnector — a fake broker with a random-walk price. No account, no
   credentials, no risk. Use this to test the whole bot safely.

2. PocketOptionsConnector — real Pocket Options automation via Playwright
   (Pocket Options has no official public API, so the bot drives the website
   like a human would). Needs your login credentials in .env.

⚠️  The page selectors below are best-effort and may need adjusting if
Pocket Options changes its website layout. They are grouped at the top of
the class so you can fix them in one place.
"""
import asyncio
import random
import re
import time


# =============================================================================
# Demo (paper-trading) connector — safe, no credentials needed
# =============================================================================
class DemoConnector:
    """Simulated broker. Price follows a random walk; trades settle after expiry."""

    PAYOUT = 0.80  # 80% payout on a win, like most Pocket Options assets

    def __init__(self, start_balance: float = 1000.0, volatility: float = 0.0012):
        self.balance = start_balance
        self.price = 1.0850
        self.volatility = volatility  # per-sample relative stdev
        self.momentum = 0.0           # makes short trends so signals appear
        self._pending = []  # list of (settle_at, direction, amount, entry_price)
        self._lock = asyncio.Lock()

    async def connect(self):
        return True

    async def close(self):
        return None

    async def set_asset(self, name: str):
        # Demo market: nudge the price to a plausible level per asset.
        self.price = 1.0850 if "EUR" in name.upper() else 1.2700

    async def get_price(self) -> float:
        # Random walk with short-lived momentum — looks like a live market and
        # produces occasional trends, so strategies actually get signals.
        self.momentum = 0.85 * self.momentum + random.gauss(0, self.volatility / 4)
        move = random.gauss(0, self.volatility) + self.momentum
        self.price *= 1 + move
        return round(self.price, 5)

    async def place_trade(self, direction: str, amount: float, expiry: int):
        self._pending.append((time.time() + expiry, direction, amount, self.price))
        return {"direction": direction, "amount": amount, "entry": self.price}

    async def get_balance(self) -> float:
        async with self._lock:
            now = time.time()
            still_pending = []
            for settle_at, direction, amount, entry in self._pending:
                if now >= settle_at:
                    if self.price == entry:
                        pass  # draw — stake refunded
                    else:
                        won = (self.price > entry and direction == "UP") or \
                              (self.price < entry and direction == "DOWN")
                        self.balance += amount * self.PAYOUT if won else -amount
                else:
                    still_pending.append((settle_at, direction, amount, entry))
            self._pending = still_pending
            return round(self.balance, 2)


# =============================================================================
# Real Pocket Options connector (Playwright browser automation)
# =============================================================================
class PocketOptionsConnector:
    """Drives the Pocket Options website with Playwright.

    ⚠️ Fragile by nature: if Pocket Options redesigns its pages, update the
    SELECTORS below. Check Pocket Options' Terms of Service — automated
    access may be against their rules and can risk your account.
    """

    # --- Adjust these if the site layout changes ------------------------------
    LOGIN_URL = "https://pocketoption.com/en/login/"
    SEL_EMAIL = "input[type='email'], input[name='email']"
    SEL_PASSWORD = "input[type='password'], input[name='password']"
    SEL_LOGIN_SUBMIT = "button[type='submit'], button:has-text('Log in'), button:has-text('Login')"
    SEL_AMOUNT = "input[name='amount'], input[placeholder*='amount' i], input[placeholder*='sum' i]"
    SEL_UP = "button:has-text('Up'), button:has-text('Higher'), button:has-text('Buy')"
    SEL_DOWN = "button:has-text('Down'), button:has-text('Lower'), button:has-text('Sell')"
    SEL_BALANCE = "[class*='balance' i], [class*='account' i]"
    SEL_PRICE = "[class*='price' i], [class*='chart' i]"
    # ---------------------------------------------------------------------------

    def __init__(self, email: str, password: str, url: str = None,
                 use_demo_account: bool = True, headless: bool = False):
        self.email = email
        self.password = password
        self.url = url or self.LOGIN_URL
        self.use_demo_account = use_demo_account
        self.headless = headless
        self._pw = None
        self._browser = None
        self._page = None

    async def connect(self) -> bool:
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Playwright is not installed. Run: pip install playwright && "
                "playwright install chromium"
            ) from exc

        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=self.headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        self._page = await self._browser.new_page()
        await self._page.goto(self.url, wait_until="domcontentloaded", timeout=60000)
        await self._login()
        return True

    async def _login(self):
        page = self._page
        await page.wait_for_selector(self.SEL_EMAIL, timeout=30000)
        await page.fill(self.SEL_EMAIL, self.email)
        await page.fill(self.SEL_PASSWORD, self.password)
        await page.click(self.SEL_LOGIN_SUBMIT)
        # Wait until the trading platform (with Up/Down buttons) appears.
        await page.wait_for_selector(self.SEL_UP, timeout=60000)
        if self.use_demo_account:
            await self._switch_to_demo_account()

    async def _switch_to_demo_account(self):
        """Click the demo/real account toggle if present (best effort)."""
        try:
            toggle = self._page.get_by_text(re.compile(r"demo", re.I)).first
            if await toggle.count():
                await toggle.click(timeout=3000)
        except Exception:
            pass  # already on demo, or toggle not found — fine

    async def close(self):
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()
        self._page = self._browser = self._pw = None

    async def set_asset(self, name: str):
        """Pick an asset from the asset list (best effort)."""
        try:
            await self._page.get_by_text(name, exact=False).first.click(timeout=5000)
        except Exception:
            pass  # asset may already be selected

    async def get_balance(self) -> float:
        text = await self._page.locator(self.SEL_BALANCE).first.inner_text(timeout=5000)
        match = re.search(r"[\d,]+\.\d{2}", text or "")
        if not match:
            raise RuntimeError(f"Could not read balance from page text: {text!r}")
        return float(match.group(0).replace(",", ""))

    async def get_price(self) -> float:
        """Read the current price shown on the chart (best effort)."""
        # Try the chart's price label first.
        try:
            text = await self._page.locator(self.SEL_PRICE).first.inner_text(timeout=3000)
            numbers = re.findall(r"\d+\.\d{2,5}", text or "")
            if numbers:
                return float(numbers[-1])
        except Exception:
            pass
        # Fallback: scan visible page text for the last plausible price.
        body = await self._page.locator("body").inner_text(timeout=5000)
        numbers = re.findall(r"\d+\.\d{4,5}", body or "")
        if not numbers:
            raise RuntimeError(
                "Could not read price — Pocket Options may have changed its "
                "page layout. Check the SELECTORS in connectors.py."
            )
        return float(numbers[-1])

    async def place_trade(self, direction: str, amount: float, expiry: int):
        page = self._page
        # Set the stake amount.
        try:
            await page.fill(self.SEL_AMOUNT, str(amount), timeout=5000)
        except Exception:
            pass
        # Set expiry if an expiry control is present (best effort).
        try:
            await page.get_by_text(re.compile(rf"{expiry}\s*s", re.I)).first.click(timeout=2000)
        except Exception:
            pass
        # Click Up / Down.
        selector = self.SEL_UP if direction == "UP" else self.SEL_DOWN
        await page.click(selector, timeout=10000)
        return {"direction": direction, "amount": amount}
