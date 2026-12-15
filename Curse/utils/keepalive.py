"""Small HTTP server so Render treats this worker as a healthy web service.

The bot itself only uses long polling, but Render's free plan expects a bound
port.  A stdlib server running in a daemon thread answers Render health checks
without adding another dependency.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

LOGGER = logging.getLogger(__name__)


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = b"Zara bot is running"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self) -> None:  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args) -> None:
        return


def start_health_server() -> ThreadingHTTPServer | None:
    port = int(os.getenv("PORT", "0") or 0)
    if not port:
        LOGGER.info("PORT is not set; health server disabled")
        return None
    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="health-server", daemon=True).start()
    LOGGER.info("Health server listening on port %s", port)
    return server


async def self_ping_loop() -> None:
    url = (os.getenv("RENDER_EXTERNAL_URL") or os.getenv("ZARA_SELF_PING_URL") or "").strip()
    if not url:
        return
    raw_interval = (
        os.getenv("ZARA_SELF_PING_INTERVAL")
        or os.getenv("SELF_PING_INTERVAL")
        or "300"
    )
    try:
        interval = max(60, int(raw_interval))
    except ValueError:
        interval = 300
    async with httpx.AsyncClient(timeout=20) as client:
        while True:
            await asyncio.sleep(interval)
            try:
                await client.get(url)
            except Exception as exc:  # noqa: BLE001
                LOGGER.debug("Self ping failed: %s", exc)
