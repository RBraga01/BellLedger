"""Exercise OKX in an isolated watch and print its actual exchange-session evidence."""
import argparse
import asyncio
import tempfile
from pathlib import Path

from .watch import SYMBOLS, Watch


async def probe(symbol):
    with tempfile.TemporaryDirectory(prefix="bellledger-probe-") as storage:
        workspace = Path(storage)
        watch = Watch(workspace)
        try:
            async with asyncio.timeout(30):
                await watch.start(symbol)
                while watch.snapshot()["state"] != "live" or watch.baseline is None:
                    await asyncio.sleep(0.1)
                ended = await watch.stop()
                if ended["ack"] != "unsubscribe":
                    raise RuntimeError("The exchange did not acknowledge stopping this watch.")
                print((workspace / "session.jsonl").read_text("utf8"), end="")
        finally:
            await watch.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", choices=SYMBOLS, default=SYMBOLS[0])
    try:
        asyncio.run(probe(parser.parse_args().symbol))
    except (TimeoutError, RuntimeError) as exc:
        parser.exit(1, f"Exchange verification incomplete: {exc or 'no timely exchange response'}\n")
