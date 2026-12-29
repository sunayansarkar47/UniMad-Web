"""Local development server entrypoint for UniMed."""

from __future__ import annotations

import os
from http.server import ThreadingHTTPServer

from unimed_core import UniMedHandler, init_db

DEFAULT_PORT = 8080


def run_server(port: int = DEFAULT_PORT) -> None:
    """Initialize SQLite database and start threaded HTTP server."""
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", port), UniMedHandler)
    print(f"UniMed server running at http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    target_port = int(os.environ.get("PORT", DEFAULT_PORT))
    run_server(target_port)
