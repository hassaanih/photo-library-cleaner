"""Starts the Photo Cleaner web UI on this computer and opens it in your browser.

Usage: python scripts/start_ui.py [--port 8765] [--no-browser]
"""

import argparse
import socket
import sys
import threading
import webbrowser
from pathlib import Path

# Allow running as `python scripts/start_ui.py` from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def free_port(preferred: int) -> int:
    for port in [preferred, *range(preferred + 1, preferred + 50), 0]:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free port found")


def main() -> None:
    ap = argparse.ArgumentParser(description="Start the Photo Cleaner web UI")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser automatically")
    args = ap.parse_args()

    import uvicorn

    from app.web.server import create_app

    port = free_port(args.port)
    url = f"http://127.0.0.1:{port}/"
    print(f"Photo Cleaner is running at {url}")
    print("Keep this window open while you use it. Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":  # required on Windows: photo analysis runs in worker processes
    main()
