#!/usr/bin/env python3
"""Launch Transformer Health Intelligence locally.

Builds the synthetic dataset + forecast payload if needed, serves the
project over a local HTTP server, and opens the app in your browser.

    python run.py               # build if missing, serve, open browser
    python run.py --rebuild     # force-regenerate data + forecast first
"""

import argparse
import socket
import threading
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAYLOAD = ROOT / "data" / "app_payload.json"


class QuietHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):   # keep the console clean
        pass


def build_payload(force: bool) -> None:
    if force or not PAYLOAD.exists():
        print("Building synthetic dataset, Duval classification and forecast ...")
        from src import pipeline
        pipeline.main()
        print()


def find_free_port(start: int, tries: int = 25) -> int:
    for port in range(start, start + tries):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit(f"No free port in {start}..{start + tries - 1}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rebuild", action="store_true",
                    help="regenerate the dataset and forecast payload first")
    ap.add_argument("--port", type=int, default=8123)
    ap.add_argument("--no-browser", action="store_true",
                    help="serve only; do not open a browser window")
    args = ap.parse_args()

    build_payload(args.rebuild)

    port = find_free_port(args.port)
    url = f"http://127.0.0.1:{port}/app/"
    server = ThreadingHTTPServer(("127.0.0.1", port),
                                 partial(QuietHandler, directory=str(ROOT)))
    print(f"Transformer Health Intelligence  ->  {url}")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.4, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
