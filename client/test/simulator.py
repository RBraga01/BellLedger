"""Film a fresh, real ETH watch using the official simulator automation API."""

import argparse
import json
import struct
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def request(url, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    headers = {} if body is None else {"Content-Type": "application/json"}
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=5) as response:
        return response.read()


def record(sim, service, output):
    def status():
        return json.loads(request(service + "/api/watch"))

    if status()["state"] != "idle":
        raise RuntimeError("Use a fresh, idle BellLedger companion for this run.")
    output.mkdir(parents=True, exist_ok=False)
    frames = output / "frames"
    frames.mkdir()
    started = time.monotonic()
    manifest = {
        "source": "Official Even Hub Simulator glasses framebuffer",
        "provider": "OKX public WebSocket tickers / ETH-USDT",
        "startedUtc": datetime.now(timezone.utc).isoformat(),
        "fps": 8, "size": [576, 288], "events": [], "frames": [],
    }
    finished = threading.Event()
    failures = []

    def elapsed():
        return round(time.monotonic() - started, 3)

    def capture():
        raw = request(sim + "/api/screenshot/glasses")
        if raw[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", raw[16:24]) != (576, 288):
            raise ValueError("Unexpected native framebuffer")
        return raw

    def film():
        try:
            while not finished.is_set():
                index = len(manifest["frames"])
                timestamp = elapsed()
                filename = f"{index:06}.png"
                (frames / filename).write_bytes(capture())
                manifest["frames"].append({"file": filename, "seconds": timestamp})
                finished.wait(max(0, (index + 1) / manifest["fps"] - elapsed()))
        except Exception as error:
            failures.append(str(error))
            finished.set()

    def until(seconds):
        finished.wait(max(0, seconds - elapsed()))
        if failures:
            raise RuntimeError(failures[0])

    def gesture(action, description):
        reply = json.loads(request(sim + "/api/input", {"action": action}))
        assert reply.get("ok"), reply
        manifest["events"].append({"seconds": elapsed(), "input": action, "description": description})

    def still(name):
        (output / (name + ".png")).write_bytes(capture())

    def check_screen(title):
        entries = json.loads(request(sim + "/api/console"))["entries"]
        last = [e["message"] for e in entries if e["message"].startswith("BellLedger: ")][-1]
        assert last == "BellLedger: " + title, (title, last)

    thread = threading.Thread(target=film)
    thread.start()
    try:
        check_screen("CHOOSE A MARKET")
        still("01-markets")
        until(4)
        gesture("down", "Select Ethereum")
        until(8)
        gesture("click", "Review Ethereum")
        until(10)
        check_screen("Ethereum")
        still("02-ethereum")
        until(14)
        gesture("click", "Start the ticker subscription")
        samples = []
        for second in range(16, 40):
            until(second)
            snap = status()
            samples.append({"seconds": elapsed(), **snap})
        manifest["samples"] = samples
        ticks = [s for s in samples if s["state"] == "live" and s["ack"] == "subscribe" and s["quote"]]
        assert ticks and len({s["quote"]["ts"] for s in ticks}) > 1, "Multiple genuine exchange updates required"
        assert all(s["symbol"] == "ETH-USDT" and s["baseline"] for s in ticks)
        check_screen("ETH-USDT · live")
        still("03-live")
        until(40)
        gesture("click", "Review stop")
        until(42)
        check_screen("Stop this watch?")
        still("04-stop-review")
        until(46)
        gesture("click", "Stop the subscription")
        until(49)
        stopped = status()
        assert stopped["state"] == "stopped" and stopped["ack"] == "unsubscribe", stopped
        manifest["stopped"] = stopped
        check_screen("Watch stopped")
        still("05-confirmation")
        until(53)
        gesture("click", "Return to market selection")
        until(54)
        check_screen("CHOOSE A MARKET")
        still("06-return")
        until(56)
    finally:
        finished.set()
        thread.join()
        manifest["durationSeconds"] = elapsed()
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    assert not failures, failures
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for raw frames and timing manifest")
    parser.add_argument("--sim", default="http://127.0.0.1:9899")
    parser.add_argument("--service", default="http://127.0.0.1:8787")
    args = parser.parse_args()
    report = record(args.sim, args.service, args.output)
    print(f"{len(report['frames'])} native frames, {report['durationSeconds']} s, OKX unsubscribe confirmed.")
