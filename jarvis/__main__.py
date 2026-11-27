"""Start Jarvis: `python -m jarvis` (åbner http://127.0.0.1:8765)."""
from __future__ import annotations

import argparse
import webbrowser

import uvicorn

from .config import load_config
from .core.factory import build
from .server.app import create_app


def main() -> None:
    p = argparse.ArgumentParser(prog="jarvis")
    p.add_argument("--host", default="127.0.0.1", help="Brug 0.0.0.0 for adgang fra telefon på samme netværk")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    args = p.parse_args()
    j = build(load_config())
    url = f"http://127.0.0.1:{args.port}/?token={j.token}"
    print(f"\n  Jarvis kører. Åbn: {url}\n")
    if not args.no_browser:
        webbrowser.open(url)
    uvicorn.run(create_app(j), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
