import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from server.watch import STALE_SECONDS, Watch, now_ms


class Market:
    """Deterministic anonymous exchange fixture. Its replies are never release evidence."""
    def __init__(self):
        self.requests = []
        self.queue = asyncio.Queue()
        self.drop_stop = False
        self.fail_once = False

    def connect(self, *_args, **_kwargs):
        return self

    async def __aenter__(self):
        if self.fail_once:
            self.fail_once = False
            raise ConnectionError("fixture unavailable")
        return self

    async def __aexit__(self, *_args):
        return False

    async def send(self, message):
        request = json.loads(message)
        self.requests.append(request)
        reply = {"event": request["op"], "arg": request["args"][0], "id": request["id"]}
        # Deliberately send an unrelated acknowledgement before the matched acknowledgement.
        self.queue.put_nowait(json.dumps({**reply, "id": "other"}))
        if request["op"] == "unsubscribe" and self.drop_stop:
            self.queue.put_nowait(ConnectionError("connection lost after request"))
        else:
            self.queue.put_nowait(json.dumps(reply))

    async def recv(self):
        event = await self.queue.get()
        if isinstance(event, Exception):
            raise event
        return event

    def tick(self, last="100", symbol="BTC-USDT", ts=None):
        arg = {"channel": "tickers", "instId": symbol}
        tick = {"instType": "SPOT", "instId": symbol, "last": last, "bidPx": "99",
                "askPx": "101", "ts": str(ts or now_ms())}
        self.queue.put_nowait(json.dumps({"arg": arg, "data": [tick]}))


class WatchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.market = Market()
        self.watch = Watch(self.directory, self.market.connect)
        self.addAsyncCleanup(self.watch.shutdown)

    async def wait_for(self, condition):
        async with asyncio.timeout(5):
            while not condition():
                await asyncio.sleep(.005)

    async def test_subscribe_ack_is_not_a_quote(self):
        result = await self.watch.start("BTC-USDT")
        self.assertEqual((result["state"], result["ack"], result["quote"]), ("subscribed", "subscribe", None))
        self.market.tick()
        await self.wait_for(lambda: self.watch.snapshot()["state"] == "live")
        self.assertEqual(self.watch.snapshot()["baseline"], "100")

    async def test_repeat_start_and_stop_are_idempotent(self):
        await asyncio.gather(self.watch.start("ETH-USDT"), self.watch.start("ETH-USDT"))
        results = await asyncio.gather(self.watch.stop(), self.watch.stop())
        self.assertEqual([r["op"] for r in self.market.requests], ["subscribe", "unsubscribe"])
        self.assertTrue(all(r["ack"] == "unsubscribe" for r in results))
        self.assertIsNone(json.loads(self.watch.file.read_text())["symbol"])

    async def test_unknown_symbol_and_silent_replacement_rejected(self):
        with self.assertRaises(ValueError):
            await self.watch.start("BAD")
        await self.watch.start("ETH-USDT")
        with self.assertRaises(ValueError):
            await self.watch.start("BTC-USDT")
        self.assertEqual(self.watch.symbol, "ETH-USDT")

    async def test_ambiguous_unsubscribe_never_claims_confirmation(self):
        await self.watch.start("ETH-USDT")
        self.market.drop_stop = True
        result = await self.watch.stop()
        self.assertEqual(result["state"], "stopped")
        self.assertIsNone(result["ack"])
        self.assertIn("unavailable", result["error"])
        self.assertIsNone(json.loads(self.watch.file.read_text())["symbol"])

    async def test_invalid_quotes_and_wrong_markets_are_ignored(self):
        await self.watch.start("BTC-USDT")
        self.market.tick("NaN")
        self.market.tick("101", symbol="ETH-USDT")
        self.market.tick("-1")
        self.market.tick("10")
        await self.wait_for(lambda: self.watch.quote is not None)
        self.assertEqual(self.watch.baseline, "10")

    async def test_stale_and_out_of_order_quotes(self):
        await self.watch.start("BTC-USDT")
        old = now_ms() - 30000
        self.market.tick("82", ts=old)
        await self.wait_for(lambda: self.watch.snapshot()["state"] == "stale")
        self.assertIsNone(self.watch.baseline)
        self.market.tick("101")
        self.market.tick("32", ts=old)
        await self.wait_for(lambda: self.watch.baseline is not None)
        self.assertEqual(self.watch.snapshot()["quote"]["last"], "101")
        self.watch.received -= STALE_SECONDS + 1
        self.assertEqual(self.watch.snapshot()["state"], "stale")

    async def test_reference_survives_restart_and_resets_for_new_watch(self):
        await self.watch.start("BTC-USDT")
        self.market.tick("100")
        await self.wait_for(lambda: self.watch.baseline is not None)
        await self.watch.shutdown()
        restored = Watch(self.directory, self.market.connect)
        self.addAsyncCleanup(restored.shutdown)
        await restored.restore()
        self.assertIsNone(restored.quote)
        self.assertEqual(restored.baseline, "100")
        await self.wait_for(lambda: restored.state == "subscribed")
        self.market.tick("102.5")
        await self.wait_for(lambda: restored.quote is not None)
        self.assertEqual(restored.snapshot()["changePct"], "+2.50")
        await restored.stop()
        await restored.start("ETH-USDT")
        self.assertIsNone(restored.baseline)

    async def test_failed_connection_retries_and_makes_new_subscription(self):
        self.market.fail_once = True
        result = await self.watch.start("ETH-USDT")
        self.assertEqual(result["state"], "offline")
        self.assertIsNone(result["ack"])
        await self.wait_for(lambda: self.watch.snapshot()["state"] == "subscribed")
        self.assertEqual(self.watch.ack, "subscribe")

    async def test_observed_public_events_exported_in_order(self):
        await self.watch.start("BTC-USDT")
        self.market.tick()
        await self.wait_for(lambda: self.watch.quote is not None)
        await self.watch.stop()
        rows = [json.loads(row) for row in (self.directory / "session.jsonl").read_text().splitlines()]
        self.assertEqual([r["type"] for r in rows], ["request", "ack", "first_tick", "request", "ack"])
        self.assertEqual(len(set(r["session"] for r in rows)), 1)
        for request, ack in [(rows[0], rows[1]), (rows[3], rows[4])]:
            self.assertEqual(request["request"]["id"], ack["requestId"])
