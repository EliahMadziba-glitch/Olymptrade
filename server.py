"""Same-origin static server plus an optional, read-only Olymptrade tick bridge.

The WebSocket protocol and event IDs are unofficial and may change. This service
never sends balance or order/trade requests. Keep OLYMPTRADE_ACCESS_TOKEN private.
"""
from __future__ import annotations

import asyncio
import json
import os
import random
import string
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    import websockets
except ImportError as exc:
    raise SystemExit("Missing dependency. Install with: pip install -r requirements.txt") from exc

ROOT = Path(__file__).resolve().parent
PAIRS = ("EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "XAUUSD", "AUDUSD")
WS_URI = "wss://ws.olymptrade.com/otp?cid_ver=1&cid_app=web%40OlympTrade%402025.2.26123%4026123&cid_device=%40%40desktop&cid_os=windows%4010"
WS_ORIGIN = "https://olymptrade.com"
WS_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"


class LiveFeed:
    def __init__(self, token: str | None):
        self._token = token
        self._lock = threading.Lock()
        self._status = "not_configured" if not token else "connecting"
        self._connected = False
        self._quotes: dict[str, dict[str, Any]] = {}
        self._thread: threading.Thread | None = None
        if token:
            self._thread = threading.Thread(target=self._thread_main, name="olymptrade-readonly-feed", daemon=True)
            self._thread.start()

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            quotes = {
                pair: quote.copy()
                for pair, quote in self._quotes.items()
                if now - quote["receivedAt"] <= 45
            }
            status = "live" if self._connected and quotes else self._status
        return {"status": status, "quotes": quotes, "serverTime": int(now * 1000), "readOnly": True}

    def _set_status(self, status: str, connected: bool = False) -> None:
        with self._lock:
            self._status = status
            self._connected = connected

    def _thread_main(self) -> None:
        asyncio.run(self._connection_supervisor())

    @staticmethod
    def _request_id() -> str:
        return "".join(random.choices(string.ascii_uppercase, k=4)) + "-" + "".join(random.choices(string.ascii_lowercase, k=2))

    async def _send(self, ws: Any, event: int, data: Any) -> None:
        # Mirrors the upstream wrapper's envelope; event codes remain undocumented.
        message = [{"t": 2, "e": event, "d": data, "uuid": self._request_id()}]
        await ws.send(json.dumps(message, separators=(",", ":")))

    async def _read_loop(self, ws: Any) -> None:
        async for raw in ws:
            try:
                messages = json.loads(raw)
            except (TypeError, json.JSONDecodeError):
                continue
            if not isinstance(messages, list):
                continue
            for message in messages:
                if not isinstance(message, dict) or message.get("e") != 1:
                    continue
                payload = message.get("d")
                if not isinstance(payload, list):
                    continue
                for tick in payload:
                    if not isinstance(tick, dict):
                        continue
                    pair = str(tick.get("p", "")).upper()
                    try:
                        price = float(tick.get("q"))
                        tick_time = int(float(tick.get("t")))
                    except (TypeError, ValueError, OverflowError):
                        continue
                    if pair not in PAIRS or not (price > 0 and price < 1e12):
                        continue
                    if tick_time < 1_000_000_000_000:
                        tick_time *= 1000
                    with self._lock:
                        self._quotes[pair] = {"price": price, "timestamp": tick_time, "receivedAt": time.time()}
                        self._connected = True
                        self._status = "live"

    async def _ping_loop(self, ws: Any) -> None:
        while True:
            await asyncio.sleep(25)
            await self._send(ws, 90, {})

    async def _connection_supervisor(self) -> None:
        delay = 4
        while True:
            self._set_status("connecting", False)
            try:
                headers = {
                    "Origin": WS_ORIGIN,
                    "User-Agent": WS_USER_AGENT,
                    "Cookie": f"access_token={self._token}",
                }
                async with websockets.connect(
                    WS_URI,
                    extra_headers=headers,
                    open_timeout=10,
                    ping_interval=None,
                    max_size=2**20,
                ) as ws:
                    delay = 4
                    self._set_status("subscribing", True)
                    reader = asyncio.create_task(self._read_loop(ws))
                    pinger = asyncio.create_task(self._ping_loop(ws))
                    try:
                        # Read-only tick subscriptions only; no account, balance, or order events.
                        for pair in PAIRS:
                            await self._send(ws, 12, [{"pair": pair}])
                            await self._send(ws, 280, [{"pair": pair}])
                            await asyncio.sleep(0.08)
                        self._set_status("waiting_for_ticks", True)
                        await reader
                    finally:
                        reader.cancel()
                        pinger.cancel()
                        await asyncio.gather(reader, pinger, return_exceptions=True)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Do not expose exception text: handshake errors can contain sensitive details.
                self._set_status("unavailable", False)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)


FEED = LiveFeed(os.environ.get("OLYMPTRADE_ACCESS_TOKEN", "").strip() or None)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/live":
            body = json.dumps(FEED.snapshot(), separators=(",", ":")).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/config":
            body = json.dumps({
                "supabaseUrl": os.environ.get("SUPABASE_URL", ""),
                "publishableKey": os.environ.get("SUPABASE_PUBLISHABLE_KEY", ""),
            }, separators=(",", ":")).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        if path not in ("/", "/index.html", "/app.js", "/styles.css"):
            self.send_error(404)
            return
        super().do_GET()

    def log_message(self, fmt: str, *args: Any) -> None:
        # Do not log headers or environment credentials.
        super().log_message(fmt, *args)


def main() -> None:
    port = int(os.environ.get("PORT", "4173"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Olymtrade Madz running at http://0.0.0.0:{port}")
    print("Live ticks: " + ("configured (read-only connection starting)" if FEED._token else "not configured; demo feed stays on"))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
