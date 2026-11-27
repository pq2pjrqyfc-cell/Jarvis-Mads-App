"""Start Jarvis: `python -m jarvis` (åbner http://127.0.0.1:8765)."""
from __future__ import annotations

import argparse
import asyncio
import socket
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
    p.add_argument("--check", action="store_true", help="Test API-nøgler/modeller og afslut")
    args = p.parse_args()
    j = build(load_config())
    if args.check:
        for r in asyncio.run(j.assistant.router.check()) or [{"model": "-", "ok": False, "detail": "ingen modeller konfigureret"}]:
            print(f"  {'OK   ' if r['ok'] else 'FEJL '} {r['model']:<22} {r['detail']}")
        return
    url = f"http://127.0.0.1:{args.port}/?token={j.token}"
    print(f"\n  Jarvis kører. Åbn på denne PC: {url}")
    if args.host == "0.0.0.0":
        ip = lan_ip()
        print(f"  Fra telefon/iPad på samme Wi-Fi: http://{ip}:{args.port}/?token={j.token}")
        print(f"  Adresse til iPhone-genveje:      http://{ip}:{args.port}")
        print(f"  Token til genvejene:             {j.token}")
        print("  Del aldrig token med andre. Brug kun på dit eget netværk.")
    print()
    if not args.no_browser:
        webbrowser.open(url)
    uvicorn.run(create_app(j), host=args.host, port=args.port, log_level="warning")


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.1.1", 80))  # sender intet, finder blot den lokale adresse
            return s.getsockname()[0]
    except OSError:
        return "DIN-PC-IP"


if __name__ == "__main__":
    main()
