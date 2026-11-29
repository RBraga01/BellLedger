# BellLedger

**See how the price has moved since you started watching.**

Start a watch on Even G2 and put your phone away. BellLedger remembers the first price it receives and shows how far the market has moved since that moment. When you finish, stop the watch from the same display.

**[Watch the 1m18s demo on YouTube](https://youtu.be/7gBtz3OOq60)** · [Download the MP4](media/bellledger-demo.mp4) · [Validation and evidence](docs/validation.md)

![The official Even Hub Simulator showing Ether at 1,672.82 USDT, down 0.09 USDT since this watch began](media/simulator-live.png)

In this recorded session, Ether started at 1,672.91 USDT. The glasses show the difference alongside the latest price, bid, ask and exchange time. [View the exchange receipts from this session](client/evidence/filmed-eth-session.jsonl)

## How it works

1. Choose Bitcoin or Ether, quoted in USDT.
2. Start the watch. BellLedger asks OKX to subscribe to the public ticker for that pair.
3. Read the last trade price and its change since your watch began. The first exchange quote sets the reference price.
4. Stop the watch. BellLedger checks the exchange response before showing a confirmed stop.

The write in this workflow changes the market-data subscription on an OKX WebSocket session. It requires no exchange account or API key and places no orders.

## Architecture

| Component | Responsibility |
| --- | --- |
| Even G2 client | Renders glanceable screens and handles wearable input with the Even Hub SDK. |
| Local service | Holds the active watch, keeps its reference price and handles reconnection. |
| OKX public feed | Acknowledges ticker subscriptions and unsubscriptions and sends timestamped spot quotes. |

## Run in the simulator

Use Python 3.12 or newer, Node.js 24, a desktop session for the simulator and network access to the OKX public WebSocket.

Create and activate a Python environment in the repository directory:

```sh
python -m venv .venv
```

On Windows PowerShell, run `.\.venv\Scripts\Activate.ps1`. On macOS or Linux, run `source .venv/bin/activate`. Then install the dependencies, build the wearable client and open the official simulator:

```sh
python -m pip install -r server/requirements.txt
npm --prefix client ci
npm --prefix client run build
python demo.py
```

The launcher serves the client and its API on the same loopback address. Close the simulator to stop the local service. To use an independent watch state for a demonstration, run `python demo.py --data-dir .local/demo-watch`.

## Checks

```sh
python -m pip install -r server/requirements-test.txt
python -m unittest discover -s server/tests -v
npm --prefix client test
npm --prefix client run build
npm --prefix client run package
```

To repeat the exchange check independently, run `python -m server.probe --symbol ETH-USDT`. It opens a separate watch and prints the actual subscription, first quote and unsubscribe receipt. To verify that a watch survives a service restart, run `python -m server.restart_probe`. Both checks use temporary storage. [Example exchange session](server/evidence/okx-public-session.jsonl) · [Recorded restart](server/evidence/okx-process-restart.json)

The `.ehpk` contains the client and declares no external network permissions. The supported desktop demonstration serves the client alongside its local service. Phone installation and physical glasses were outside the validation scope.

## Hackathon provenance

Built for the **Exchanges & Stocks** track of the 2026 Heads Up hackathon. The BellLedger application, its interface, tests and presentation were created for this entry during the hackathon. Pre-existing components include the public Even Hub SDK and official simulator, Vite, Python libraries and the OKX API. Version pins are in the client lockfile and server requirements. Development used OpenAI Codex. The demo identifies simulator footage and illustrative material on screen.

[Even Hub developer documentation](https://hub.evenrealities.com/docs/getting-started/overview) · [OKX public WebSocket documentation](https://www.okx.com/docs-v5/en/#websocket-api-subscribe)
