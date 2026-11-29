"""One durable watch and one short-lived, exchange-acknowledged public ticker session."""
import asyncio
import json
import logging
import os
import time
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path

from websockets.asyncio.client import connect


PUBLIC_FEED = "wss://ws.okx.com/ws/v5/public"
SYMBOLS = ("BTC-USDT", "ETH-USDT")
STALE_SECONDS = 15
SESSION_SECONDS = 25
LOG = logging.getLogger(__name__)


class FeedError(Exception):
    pass


def now_ms():
    return time.time_ns() // 1_000_000


def price(text):
    if not isinstance(text, str) or len(text) > 40:
        raise ValueError("Invalid price")
    number = Decimal(text)
    if not number.is_finite() or not Decimal("0") < number < Decimal("1e18"):
        raise ValueError("Invalid price")
    return text


class Watch:
    def __init__(self, directory: Path, connector=connect):
        self.directory = directory
        self.connector = connector
        self.directory.mkdir(parents=True, exist_ok=True)
        self.file = directory / "watch.json"
        self.lock = asyncio.Lock()
        self.state = "idle"
        self.symbol = self.baseline = self.ack = self.quote = self.error = None
        self.updated = None
        self.task = None
        self.stop_requested = asyncio.Event()
        self.first_attempt = asyncio.Event()
        self.received = 0.0
        self.session = None

    def persist(self, symbol, baseline):
        tmp = self.file.with_suffix(".tmp")
        with tmp.open("w", encoding="utf8") as handle:
            json.dump({"symbol": symbol, "baseline": baseline}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, self.file)

    def evidence(self, kind, **values):
        row = {"at": now_ms(), "session": self.session, "provider": "OKX", "symbol": self.symbol,
               "type": kind, **values}
        with (self.directory / "session.jsonl").open("a", encoding="utf8") as out:
            out.write(json.dumps(row, separators=(",", ":")) + "\n")

    async def restore(self):
        if self.file.exists():
            data = json.loads(self.file.read_text("utf8"))
            if data["symbol"] is not None:
                if data["symbol"] not in SYMBOLS:
                    raise ValueError("Unsupported symbol in saved watch")
                if data["baseline"] is not None:
                    price(data["baseline"])
                self.begin(data["symbol"], data["baseline"])

    def begin(self, symbol, baseline):
        self.symbol, self.baseline = symbol, baseline
        self.state, self.quote, self.ack = "connecting", None, None
        self.error = self.updated = None
        self.stop_requested = asyncio.Event()
        self.first_attempt = asyncio.Event()
        self.task = asyncio.create_task(self.run())

    async def start(self, symbol):
        async with self.lock:
            if symbol not in SYMBOLS:
                raise ValueError("Choose BTC-USDT or ETH-USDT")
            if self.task:
                if self.symbol != symbol:
                    raise ValueError("Stop the active watch before changing markets")
            else:
                self.persist(symbol, None)
                self.begin(symbol, None)
            await self.first_attempt.wait()
            return self.snapshot()

    async def stop(self):
        async with self.lock:
            if self.task:
                self.persist(None, None)
                self.stop_requested.set()
                await self.task
                self.task = None
                self.state = "stopped"
                if self.ack != "unsubscribe":
                    self.ack = None
                    self.error = "Local watch stopped. Exchange acknowledgement unavailable."
            return self.snapshot()

    async def shutdown(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None

    def snapshot(self):
        state = self.state
        if state == "live" and self.quote and (
            time.monotonic() - self.received > STALE_SECONDS or
            abs(now_ms() - self.quote["ts"]) > STALE_SECONDS * 1000
        ):
            state = "stale"
        change = None
        if self.quote and self.baseline:
            change = f"{(Decimal(self.quote['last']) / Decimal(self.baseline) - 1) * 100:+.2f}"
        return {"provider": "OKX", "state": state, "symbol": self.symbol, "ack": self.ack,
                "quote": self.quote, "baseline": self.baseline, "changePct": change,
                "updatedAt": self.updated, "error": self.error}

    async def operation(self, ws, operation, arg):
        request = {"id": uuid.uuid4().hex[:12], "op": operation, "args": [arg]}
        await ws.send(json.dumps(request))
        self.evidence("request", request=request)
        async with asyncio.timeout(6):
            while True:
                message = json.loads(await ws.recv())
                if message.get("event") == "error":
                    raise FeedError("Exchange rejected the request")
                if (message.get("id") == request["id"] and message.get("event") == operation
                        and message.get("arg") == arg):
                    self.ack = operation
                    self.updated = now_ms()
                    self.evidence("ack", event=operation, requestId=request["id"], channel=arg["channel"])
                    return

    def update(self, message, arg):
        if message.get("arg") != arg:
            return
        if message.get("event") == "error":
            raise FeedError("Exchange reported an error")
        for item in message.get("data", []):
            if item.get("instId") != self.symbol or item.get("instType") != "SPOT":
                continue
            try:
                quote = {"last": price(item["last"]), "bid": price(item["bidPx"]),
                         "ask": price(item["askPx"]), "ts": int(item["ts"])}
                if quote["ts"] <= 0 or (self.quote and quote["ts"] < self.quote["ts"]):
                    continue
            except (InvalidOperation, KeyError, ValueError, TypeError):
                continue
            # A historical tick must not become the reference for a newly started watch.
            fresh = abs(now_ms() - quote["ts"]) <= STALE_SECONDS * 1000
            if self.baseline is None and fresh:
                self.persist(self.symbol, quote["last"])
                self.baseline = quote["last"]
            if self.state == "subscribed":
                self.evidence("first_tick", quote=quote)
            self.state, self.quote = "live", quote
            self.received = time.monotonic()
            self.updated = now_ms()

    async def session_loop(self):
        arg = {"channel": "tickers", "instId": self.symbol}
        self.session = uuid.uuid4().hex[:12]
        async with self.connector(PUBLIC_FEED, open_timeout=6, close_timeout=2, max_size=65536) as ws:
            await self.operation(ws, "subscribe", arg)
            self.state = "subscribed"
            self.first_attempt.set()
            last_data = time.monotonic()
            while not self.stop_requested.is_set():
                try:
                    raw = await asyncio.wait_for(ws.recv(), 0.5)
                except TimeoutError:
                    if time.monotonic() - last_data >= SESSION_SECONDS:
                        raise FeedError("No recent market updates")
                    continue
                if self.stop_requested.is_set():
                    break
                if raw != "pong":
                    self.update(json.loads(raw), arg)
                    last_data = max(last_data, self.received)
            await self.operation(ws, "unsubscribe", arg)

    async def run(self):
        delay = 1
        while not self.stop_requested.is_set():
            self.state, self.ack, self.error = "connecting", None, None
            try:
                await self.session_loop()
            except Exception as exc:
                # Keep task state observable after connection, decoding or storage failures.
                LOG.warning("Public feed unavailable (%s)", type(exc).__name__)
                delay = 1 if self.state == "live" else min(delay * 2, 16)
                self.state, self.ack = "offline", None
                self.error = "Market feed unavailable. Retrying."
                self.updated = now_ms()
                self.first_attempt.set()
                try:
                    await asyncio.wait_for(self.stop_requested.wait(), delay)
                except TimeoutError:
                    pass
