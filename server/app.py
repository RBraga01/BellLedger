"""Run with python -m server.app. The bridge accepts requests from loopback only."""
import argparse
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from .storage import exclusive_watch_directory
from .watch import Watch


LOCAL_NAMES = {"127.0.0.1", "localhost", "::1"}


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Empty):
    symbol: str


def create_app(watch, assets=None):
    @asynccontextmanager
    async def lifespan(_app):
        with exclusive_watch_directory(watch.directory):
            await watch.restore()
            try:
                yield
            finally:
                await watch.shutdown()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def local_only(request, next_handler):
        try:
            host = urlsplit("//" + request.headers.get("host", "")).hostname
            origin = urlsplit(request.headers.get("origin", ""))
        except ValueError:
            return JSONResponse({"error": "Invalid request origin"}, status_code=403)
        if host not in LOCAL_NAMES or (
            request.headers.get("origin") and (origin.scheme not in {"http", "https"} or origin.hostname not in LOCAL_NAMES)
        ):
            return JSONResponse({"error": "Loopback access only"}, status_code=403)
        if request.method == "POST" and request.headers.get("content-type", "").split(";")[0] != "application/json":
            return JSONResponse({"error": "JSON required"}, status_code=415)
        response = await next_handler(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/watch")
    async def status():
        return watch.snapshot()

    @app.post("/api/watch/start")
    async def start(body: Start):
        try:
            result = await watch.start(body.symbol)
        except ValueError as error:
            return JSONResponse({"error": str(error)}, status_code=409)
        return JSONResponse(result, status_code=503 if result["state"] == "offline" else 200)

    @app.post("/api/watch/stop")
    async def stop(_body: Empty):
        result = await watch.stop()
        return JSONResponse(result, status_code=503 if result["error"] else 200)

    if assets is None:
        assets = Path(__file__).resolve().parents[1] / "client" / "dist"
    if (assets / "index.html").is_file():
        app.mount("/", StaticFiles(directory=assets, html=True), name="client")
    return app


def main():
    parser = argparse.ArgumentParser(description="BellLedger local market-data companion")
    parser.add_argument("--port", type=int, default=8787)
    data_home = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    parser.add_argument("--data-dir", type=Path, default=data_home / "BellLedger")
    args = parser.parse_args()
    uvicorn.run(create_app(Watch(args.data_dir)), host="127.0.0.1", port=args.port,
                proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
