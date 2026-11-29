# Developing BellLedger

Run commands from the repository root. The wearable client uses JavaScript, Vite and the public Even Hub SDK. The Python service owns the OKX connection and saves the starting price for the active watch. The client reads and changes that watch through the local service. Network-dependent checks are separate from the offline test suite.

| Task | Command |
| --- | --- |
| Install test tools | `python -m pip install -r server/requirements-test.txt` and `npm --prefix client ci` |
| Test the service | `python -m unittest discover -s server/tests -v` |
| Run one service test file | `python -m unittest discover -s server/tests -p test_watch.py -v` |
| Run client tests | `npm --prefix client test` |
| Run one client test | `node --test --test-name-pattern="both supported markets" client/test/view.test.js` |
| Build | `npm --prefix client run build` |
| Package the client | `npm --prefix client run package` |
| Open the official simulator | `python demo.py` |

CI runs both test suites, the production build and package creation. There is no separate lint command. Keep the application loopback-only. A confirmed stop requires a matching exchange acknowledgement.
