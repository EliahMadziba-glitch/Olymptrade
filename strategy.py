"""
Trading strategies.

Each strategy receives a list of candles (dicts with open/high/low/close)
and returns "UP", "DOWN", or None when there is no clear signal.

These are simple, classic indicators. They are NOT guaranteed to make money —
binary options are high-risk and most retail traders lose. Always test in
demo mode first.
"""


def _closes(candles):
    return [c["close"] for c in candles]


def ema(values, period):
    """Exponential moving average of the last `period` values."""
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    e = sum(values[-period:]) / period
    for v in values[-period + 1:]:
        e = v * k + e * (1 - k)
    return e


def rsi(values, period=14):
    """Relative Strength Index (0-100) of the last `period` values."""
    if len(values) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, period + 1):
        diff = values[-i] - values[-i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


# --- Strategies ---------------------------------------------------------------

def rsi_signal(candles, period=14, oversold=30, overbought=70):
    """Mean-reversion: buy oversold (UP), sell overbought (DOWN)."""
    if len(candles) < period + 2:
        return None
    value = rsi(_closes(candles), period)
    if value is None:
        return None
    if value <= oversold:
        return "UP"
    if value >= overbought:
        return "DOWN"
    return None


def ema_signal(candles, fast=9, slow=21):
    """Trend-following: fast EMA above slow EMA -> UP, below -> DOWN."""
    if len(candles) < slow + 2:
        return None
    closes = _closes(candles)
    f, s = ema(closes, fast), ema(closes, slow)
    if f is None or s is None:
        return None
    if f > s:
        return "UP"
    if f < s:
        return "DOWN"
    return None


def trend_signal(candles, period=50):
    """Price vs EMA(50) plus short momentum confirmation."""
    if len(candles) < period + 3:
        return None
    closes = _closes(candles)
    e = ema(closes, period)
    if e is None:
        return None
    momentum = closes[-1] - closes[-4]
    if closes[-1] > e and momentum > 0:
        return "UP"
    if closes[-1] < e and momentum < 0:
        return "DOWN"
    return None


STRATEGIES = {
    "rsi": rsi_signal,
    "ema": ema_signal,
    "trend": trend_signal,
}


def get_signal(strategy_name: str, candles):
    """Run the named strategy (falls back to RSI)."""
    fn = STRATEGIES.get((strategy_name or "rsi").lower(), rsi_signal)
    return fn(candles)


# How many candles each strategy needs before it can produce a signal.
MIN_CANDLES = {"rsi": 16, "ema": 23, "trend": 53}
