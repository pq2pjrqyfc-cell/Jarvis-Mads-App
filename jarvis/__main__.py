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
    p.add_argument("--port", type=int, default=None, help="Standard: første ledige af faste porte (huskes)")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--check", action="store_true", help="Test API-nøgler/modeller og afslut")
    args = p.parse_args()
    j = build(load_config())
    if args.check:
        for r in asyncio.run(j.assistant.router.check()) or [{"model": "-", "ok": False, "detail": "ingen modeller konfigureret"}]:
            print(f"  {'OK   ' if r['ok'] else 'FEJL '} {r['model']:<22} {r['detail']}")
        return
    args.port = choose_port(args.host, args.port, j.cfg.data_dir / "port")
    if args.port is None:
        print("\n  Kunne ikke finde en ledig port. Genstart PC'en og prøv igen.\n")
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


PORT_CANDIDATES = [8765, 47800, 51234, 18765, 28765, 38765, 5080, 7070]


def _bindable(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:  # fx WinError 10013 (port reserveret af Windows/Hyper-V) eller i brug
            return False


def choose_port(host: str, wanted: int | None, memo) -> int | None:
    """Vælg en ledig port og husk den, så adressen (og iPhone-genvejene) forbliver den samme."""
    saved = None
    try:
        saved = int(memo.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pass
    order = [p for p in [wanted, saved, *PORT_CANDIDATES] if p]
    for port in dict.fromkeys(order):
        if _bindable(host, port):
            if port != saved:
                try:
                    memo.write_text(str(port), encoding="utf-8")
                except OSError:
                    pass
            if wanted and port != wanted:
                print(f"  Port {wanted} er optaget eller blokeret af Windows. Bruger {port} i stedet.")
            return port
    return None


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.1.1", 80))  # sender intet, finder blot den lokale adresse
            return s.getsockname()[0]
    except OSError:
        return "DIN-PC-IP"


if __name__ == "__main__":
    main()
