"""Start Jarvis: `python -m jarvis` (åbner http://127.0.0.1:8765)."""
from __future__ import annotations

import argparse
import asyncio
import os
import socket
import sys
import webbrowser

import uvicorn

from .config import load_config
from .core.factory import build
from .server.app import create_app


def disable_quick_edit() -> None:
    """Windows: et klik i det sorte vindue (QuickEdit) sætter programmet på pause. Slå det fra for dette vindue."""
    import sys
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32  # type: ignore[attr-defined]
        h = k.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if k.GetConsoleMode(h, ctypes.byref(mode)):
            # fjern ENABLE_QUICK_EDIT_MODE (0x40), behold ENABLE_EXTENDED_FLAGS (0x80) så ændringen gælder
            k.SetConsoleMode(h, (mode.value & ~0x40) | 0x80)
    except Exception:
        pass


def main() -> None:
    disable_quick_edit()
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
    # kører Jarvis allerede (fx startet i baggrunden ved login)? Så åbn bare vinduet i stedet for at starte igen
    try:
        old = int((j.cfg.data_dir / "port").read_text().strip())
        import httpx
        if httpx.get(f"http://127.0.0.1:{old}/api/health", timeout=1.5).status_code == 200:
            print(f"\n  Jarvis kører allerede i baggrunden. Åbner vinduet...\n")
            if not args.no_browser:
                _open_browser(f"http://127.0.0.1:{old}/?token={j.token}")
            return
    except Exception:
        pass
    args.port = choose_port(args.host, args.port, j.cfg.data_dir / "port")
    if args.port is None:
        print("\n  Kunne ikke finde en ledig port. Genstart PC'en og prøv igen.\n")
        return
    url = f"http://127.0.0.1:{args.port}/?token={j.token}"
    print(f"\n  Jarvis kører. Åbn på denne PC: {url}")
    ts = tailscale_url(args.port)
    if ts:
        print(f"  Fra telefon/iPad (Tailscale):  {ts}/?token={j.token}")
    if args.host == "0.0.0.0":
        ip = lan_ip()
        print(f"  Fra telefon/iPad på samme Wi-Fi: http://{ip}:{args.port}/?token={j.token}")
        print(f"  Adresse til iPhone-genveje:      http://{ip}:{args.port}")
        print(f"  Token til genvejene:             {j.token}")
        print("  Del aldrig token med andre. Brug kun på dit eget netværk.")
    print()
    from .voice.client import start_voice_server
    vs = start_voice_server(j.cfg.data_dir)
    print("  Lokal stemme (Røst + Whisper) starter på grafikkortet..." if vs else
          "  Lokal stemmeserver er ikke installeret (bruger Piper/browser).")
    if not args.no_browser:
        _open_browser(url)
    try:
        app = create_app(j)
        server = uvicorn.Server(uvicorn.Config(app, host=args.host, port=args.port, log_level="warning"))
        app.state.uv_server = server  # så skrivebordsappen kan stoppe kernen pænt
        server.run()
    finally:
        if vs:
            vs.terminate()


def _open_browser(url: str) -> None:
    """Åbn Jarvis som eget app-vindue i Edge, hvor lyd må spille uden klik (så velkomsten kan siges højt).
    Falder tilbage til standardbrowseren."""
    import subprocess
    if sys.platform.startswith("win"):
        for exe in (os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
                    os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")):
            if os.path.exists(exe):
                try:
                    subprocess.Popen([exe, f"--app={url}", "--autoplay-policy=no-user-gesture-required"])
                    return
                except OSError:
                    break
    webbrowser.open(url)


def _tailscale_exe() -> str | None:
    import os
    import shutil
    exe = shutil.which("tailscale")
    win = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe")
    return exe or (win if os.path.exists(win) else None)


def tailscale_url(port: int) -> str | None:
    """Hvis `tailscale serve` peger på Jarvis' port, returnér den sikre https-adresse."""
    import json
    import subprocess
    exe = _tailscale_exe()
    if not exe:
        return None
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        st = json.loads(subprocess.run([exe, "status", "--json"], capture_output=True, text=True,
                                       timeout=4, creationflags=flags).stdout or "{}")
        serve = subprocess.run([exe, "serve", "status", "--json"], capture_output=True, text=True,
                               timeout=4, creationflags=flags).stdout or ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    dns = ((st.get("Self") or {}).get("DNSName") or "").rstrip(".")
    if dns and f":{port}" in serve:
        return f"https://{dns}"
    return None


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
