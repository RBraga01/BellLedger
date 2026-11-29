"""Launch the built wearable app in the official simulator with its own local service."""
import argparse
import contextlib
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLIENT = ROOT / "client"


def simulator_binary():
    if not (CLIENT / "dist/index.html").is_file():
        raise RuntimeError("Build the wearable client first: cd client, then npm ci and npm run build.")
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Install Node.js to run the Even Hub Simulator.")
    script = (
        "const name = process.platform === 'win32' ? 'evenhub-simulator.exe' : 'evenhub-simulator';"
        "console.log(require.resolve('@evenrealities/sim-' + process.platform + '-' + process.arch + '/bin/' + name))"
    )
    result = subprocess.run([node, "-e", script], cwd=CLIENT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError("The official simulator binary is missing for this platform. Run npm ci in client.")
    return result.stdout.strip()


@contextlib.contextmanager
def child(args):
    process = subprocess.Popen(args, cwd=ROOT)
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=6)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def run(port, data_dir):
    simulator = simulator_binary()
    # Ask the OS for a free local port by default; also catch fixed-port collisions.
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", port))
        port = reservation.getsockname()[1]
    address = f"http://127.0.0.1:{port}"
    args = [sys.executable, "-m", "server.app", "--port", str(port)]
    if data_dir:
        args.extend(["--data-dir", str(data_dir.resolve())])
    with child(args) as service:
        for _ in range(100):
            if service.poll() is not None:
                raise RuntimeError("BellLedger service exited during startup. Check the message above.")
            try:
                with urllib.request.urlopen(address + "/api/watch", timeout=0.5) as response:
                    if response.status == 200:
                        break
            except urllib.error.URLError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError("Timed out waiting for the local BellLedger service.")
        print(f"BellLedger is running at {address}. Close the simulator to finish.", flush=True)
        with child([simulator, address]) as display:
            return display.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0, help="local service port (default: an available port)")
    parser.add_argument("--data-dir", type=Path, help="optional directory for this watch's state")
    options = parser.parse_args()
    try:
        sys.exit(run(options.port, options.data_dir))
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, RuntimeError) as exc:
        sys.exit(str(exc))
