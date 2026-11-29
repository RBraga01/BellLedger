"""Verify a live OKX watch across service restarts in an isolated temporary folder."""
import argparse
import json
import multiprocessing
import socket
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import uvicorn

from .app import create_app
from .watch import SYMBOLS, Watch


def serve(folder, pipe):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        pipe.send(listener.getsockname()[1])
        pipe.close()
        config = uvicorn.Config(create_app(Watch(folder)), log_level="error", proxy_headers=False)
        uvicorn.Server(config).run(sockets=[listener])


def request(port, endpoint="/api/watch", body=None):
    data = None if body is None else json.dumps(body).encode()
    url = f"http://127.0.0.1:{port}{endpoint}"
    req = Request(url, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=15) as response:
        return json.load(response)


def wait_for(port, predicate):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        try:
            state = request(port)
            if predicate(state):
                return state
        except URLError:
            pass  # The listener may be ready before the first HTTP request.
        time.sleep(0.1)
    raise RuntimeError("The local service did not reach the expected state.")


@contextmanager
def service(folder):
    context = multiprocessing.get_context("spawn")
    reader, writer = context.Pipe(duplex=False)
    with reader, writer:
        process = context.Process(target=serve, args=(folder, writer))
        process.start()
        try:
            if not reader.poll(10):
                raise RuntimeError("The local service could not start.")
            port = reader.recv()
            wait_for(port, lambda state: "provider" in state)
            yield port
        finally:
            process.terminate()
            process.join(5)
            if process.is_alive():
                process.kill()
                process.join(5)
            process.close()


def verify(folder, symbol):
    def live(state):
        return state["state"] == "live" and state["baseline"] and state["ack"] == "subscribe"

    with service(folder) as first:
        request(first, "/api/watch/start", {"symbol": symbol})
        before = wait_for(first, live)
    with service(folder) as second:
        after = wait_for(second, live)
        if after["baseline"] != before["baseline"] or after["symbol"] != symbol:
            raise RuntimeError("The active watch reference changed after restart.")
        stopped = request(second, "/api/watch/stop", {})
        if stopped["state"] != "stopped" or stopped["ack"] != "unsubscribe":
            raise RuntimeError("The exchange did not acknowledge the stop.")
    with service(folder) as third:
        final = request(third)
        if final["state"] != "idle":
            raise RuntimeError("A stopped watch resumed unexpectedly.")
    events = [json.loads(line) for line in (folder / "session.jsonl").read_text("utf8").splitlines()]
    return {"source": "OKX public spot tickers", "beforeRestart": before, "afterRestart": after,
            "stopAcknowledgement": stopped["ack"], "afterSecondRestart": final["state"],
            "events": events}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", choices=SYMBOLS, default="ETH-USDT")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bellledger-restart-") as folder:
        print(json.dumps(verify(Path(folder), args.symbol), indent=2))
