# What was tested

## One watch, from start to stop

On 29 November 2026 the official Even Hub Simulator recorded 56 continuous seconds at its native 576 × 288 resolution. Six gestures selected Ether, reviewed the market, started the watch, reviewed the stop, confirmed it and returned to market selection. The service sampled 24 distinct exchange timestamps. The recording and the receipts share session `56150fa05073`.

| Moment in the ETH-USDT watch | Observed result |
| --- | --- |
| Start | OKX acknowledged the ticker subscription at 19:11:37.967 UTC. |
| First fresh quote | 1,672.91 USDT became the starting price. |
| Later quote shown in the README | 1,672.82 USDT, a decrease of 0.09 USDT. |
| Stop | OKX acknowledged the unsubscribe request at 19:12:09.222 UTC. |

[Watch the demo](https://youtu.be/7gBtz3OOq60) · [Native display capture](../client/evidence/native-live.png) · [Gesture timeline](../client/evidence/simulator-session.json) · [Exchange messages](../client/evidence/filmed-eth-session.jsonl)

## Restart and connection loss

In a separate live Bitcoin session the simulator and service were both restarted. The wearable returned to the active watch with the original 60,595.30 USDT reference. Swiping away from the stop prompt kept the watch running. A second stop request received the exchange acknowledgement. In a separate automated ETH-USDT run, three successive service processes verified that the reference survives an interruption and that a confirmed stop stays stopped. [Recorded service restart](../server/evidence/okx-process-restart.json)

Fourteen service tests cover request validation, state storage, duplicate requests, conflicting markets, reconnects, stale ticks, missing acknowledgements and concurrent access to a watch folder. Seven client tests cover the gesture mapping, market selection, unavailable data, display states, timestamp and price formatting, and the difference between a local and an exchange-confirmed stop. These tests use controlled fixtures. The linked exchange evidence was obtained separately from OKX's public service.

## Build and distribution

The release uses the public Even Hub SDK 0.0.16, simulator 0.9.5 and Even Hub CLI 0.2.0. Vite builds the client and the official CLI creates an `.ehpk` containing the web assets and SDK notice. The manifest declares zero external network permissions. In the supported demonstration, `demo.py` serves the app and its API on one loopback address. Only the local service contacts OKX. Live prices require access to OKX's public WebSocket from the demonstration computer.

The [video](https://youtu.be/7gBtz3OOq60) contains a continuous official-simulator recording, an exchange-data summary, a labelled workplace illustration and an original instrumental score. The receipt panel was composed from the recorded messages. Physical G2 hardware and standalone phone installation were outside the test scope.
