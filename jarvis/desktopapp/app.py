"""Jarvis som rigtigt skrivebordsprogram (Jarvis.exe).

Eget vindue (Microsoft Edge WebView2 via pywebview), ikon i proceslinjen og i bakken ved uret.
Appen er kun "skallen": selve Jarvis-kernen (FastAPI) kører videre i baggrunden, så telefonen stadig
virker, når vinduet lukkes. Krydset skjuler vinduet til bakken; "Afslut Jarvis helt" stopper også kernen.

Modulet bruger kun standardbiblioteket + pywebview/pystray/Pillow, så PyInstaller kan pakke det til en lille
.exe, der ikke behøver resten af Jarvis' afhængigheder. Token læses internt og vises/logges aldrig.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_ID = "Mads.Jarvis.Desktop"
SINGLE_PORT = 47809          # én kørende app ad gangen; et nyt klik viser blot vinduet
BG = "#05080d"

LOADING_HTML = f"""<!doctype html><html><body style="margin:0;background:{BG};color:#7fe3ff;
font-family:Segoe UI,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh">
<div style="text-align:center"><div style="font-size:42px;letter-spacing:12px">J.A.R.V.I.S</div>
<div id=m style="margin-top:18px;opacity:.75">Starter Jarvis-kernen ...</div></div></body></html>"""


# ---------- stier ----------

def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    return Path(sys.executable).resolve().parent if frozen() else Path(__file__).resolve().parent


def jarvis_root() -> Path:
    """Mappen med Jarvis' kode. Installationen skriver den i jarvis_path.txt ved siden af Jarvis.exe."""
    env = os.environ.get("JARVIS_HOME")
    if env:
        return Path(env)
    f = app_dir() / "jarvis_path.txt"
    if f.exists():
        p = f.read_text(encoding="utf-8-sig").strip().strip('"')
        if p:
            return Path(p)
    return Path(__file__).resolve().parents[2]


def data_dir(root: Path) -> Path:
    d = os.environ.get("JARVIS_DATA_DIR")
    if d:
        return Path(d) if Path(d).is_absolute() else root / d
    for name in ("jarvis.yaml", "jarvis.example.yaml"):  # lille parser: kun 'data_dir:' på øverste niveau
        cfg = root / "config" / name
        if cfg.exists():
            for line in cfg.read_text(encoding="utf-8").splitlines():
                if line.startswith("data_dir:"):
                    v = line.split(":", 1)[1].split("#")[0].strip().strip("'\"")
                    if v:
                        return Path(v) if Path(v).is_absolute() else root / v
            break
    return root / "data"


def local_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Jarvis"


def backend_python(root: Path) -> list[str]:
    """Python til kernen: Jarvis' venv (pythonw = intet sort vindue). Uden for .exe: samme fortolker."""
    if not frozen():
        return [sys.executable]
    scripts = local_dir() / "venv" / "Scripts"
    for exe in ("pythonw.exe", "python.exe"):
        if (scripts / exe).exists():
            return [str(scripts / exe)]
    return ["py", "-3"]


# ---------- kernen ----------

def _read(p: Path) -> str | None:
    try:
        return p.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def healthy(port: int, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


class Backend:
    def __init__(self, root: Path):
        self.root, self.data = root, data_dir(root)

    @property
    def port(self) -> int | None:
        v = _read(self.data / "port")
        return int(v) if v and v.isdigit() else None

    @property
    def token(self) -> str | None:
        return _read(self.data / "api_token")

    def running(self) -> bool:
        return bool(self.port and healthy(self.port))

    def url(self) -> str | None:
        if not (self.port and self.token):
            return None
        return f"http://127.0.0.1:{self.port}/?token={self.token}"

    def start(self) -> None:
        log = local_dir() / "baggrund.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        flags = 0
        if sys.platform.startswith("win"):
            flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        with open(log, "ab") as fh:
            subprocess.Popen([*backend_python(self.root), "-m", "jarvis", "--no-browser"], cwd=self.root,
                             stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             creationflags=flags, env=env, close_fds=True)

    def ensure(self, timeout: float = 120, on_wait=None) -> bool:
        if self.running():
            return True
        self.start()
        t0 = time.time()
        while time.time() - t0 < timeout:
            time.sleep(1)
            if self.running():
                return True
            if on_wait:
                on_wait(int(time.time() - t0))
        return False

    def shutdown(self, wait: float = 20) -> bool:
        port, tok = self.port, self.token
        if not (port and tok and healthy(port)):
            return True
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/system/shutdown", data=b"{}", method="POST",
                                         headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=5).read()
        except Exception:
            return False
        t0 = time.time()
        while time.time() - t0 < wait:
            if not healthy(port, 0.7):
                return True
            time.sleep(0.5)
        return False


# ---------- kun én app ad gangen ----------

def claim_single_instance(on_show) -> socket.socket | None:
    """Returnerer en lyttende socket, hvis vi er den første. Ellers bedes den kørende app vise sig."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", SINGLE_PORT))
    except OSError:
        s.close()
        try:
            with socket.create_connection(("127.0.0.1", SINGLE_PORT), timeout=2) as c:
                c.sendall(b"show")
        except OSError:
            pass
        return None
    s.listen(4)

    def loop():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            with c:
                if c.recv(16).startswith(b"show"):
                    on_show()
    threading.Thread(target=loop, daemon=True).start()
    return s


# ---------- vindue og bakke ----------

def open_edge_app(url: str) -> None:
    """Nødløsning uden pywebview: Edge som app-vindue (samme som python -m jarvis gør)."""
    if sys.platform.startswith("win"):
        for exe in (os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
                    os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")):
            if os.path.exists(exe):
                subprocess.Popen([exe, f"--app={url}", "--autoplay-policy=no-user-gesture-required"])
                return
    webbrowser.open(url)



def icon_path() -> Path | None:
    for p in (app_dir() / "jarvis.ico", jarvis_root() / "ui" / "assets" / "jarvis.ico"):
        if p.exists():
            return p
    return None


class DesktopApp:
    def __init__(self, hidden: bool = False):
        self.backend = Backend(jarvis_root())
        self.hidden = hidden
        self.window = None
        self.tray = None
        self.quitting = False
        self.told_tray = False

    # vindue
    def show(self):
        if self.window:
            try:
                self.window.show()
                self.window.restore()
            except Exception:
                pass

    def hide(self):
        if self.window:
            self.window.hide()

    def _on_closing(self):
        if self.quitting:
            return True
        self.hide()  # krydset skjuler kun vinduet; Jarvis kører videre (også for telefonen)
        if self.tray and not self.told_tray:
            self.told_tray = True
            try:
                self.tray.notify("Jarvis kører videre her ved uret. Højreklik for at afslutte helt.", "Jarvis")
            except Exception:
                pass
        return False

    def _load(self):
        w = self.window
        msg = lambda t: w.evaluate_js(f"var m=document.getElementById('m');if(m)m.textContent={json.dumps(t)}")  # noqa: E731
        if not self.backend.ensure(on_wait=lambda s: msg(f"Starter Jarvis-kernen ... {s} sek.")):
            msg("Jarvis-kernen startede ikke. Se %LOCALAPPDATA%\\Jarvis\\baggrund.log eller kør start_jarvis.bat.")
            return
        url = self.backend.url()
        if url:
            w.load_url(url)

    def restart_backend(self):
        if self.window:
            self.window.load_html(LOADING_HTML.replace("Starter", "Genstarter"))
        self.backend.shutdown()
        threading.Thread(target=self._load, daemon=True).start()

    def open_in_browser(self):
        url = self.backend.url()
        if url:
            webbrowser.open(url)

    def quit_all(self):
        self.quitting = True
        self.backend.shutdown()
        self.quit_window()

    def quit_window(self):
        self.quitting = True
        if self.tray:
            self.tray.stop()
        if self.window:
            self.window.destroy()

    def _tray(self):
        try:
            import pystray
            from PIL import Image
        except ImportError:
            return None
        ip = icon_path()
        img = Image.open(ip) if ip else Image.new("RGB", (64, 64), (0, 180, 230))
        M = pystray.MenuItem
        menu = pystray.Menu(
            M("Åbn Jarvis", lambda: self.show(), default=True),
            M("Åbn i browser", lambda: self.open_in_browser()),
            pystray.Menu.SEPARATOR,
            M("Genstart Jarvis", lambda: self.restart_backend()),
            M("Luk vinduet (Jarvis kører videre)", lambda: self.quit_window()),
            M("Afslut Jarvis helt", lambda: self.quit_all()),
        )
        t = pystray.Icon("Jarvis", img, "Jarvis", menu)
        t.run_detached()
        return t

    def run(self) -> int:
        lock = claim_single_instance(self.show)
        if lock is None:
            return 0  # kører allerede: den anden app viser sit vindue
        try:
            import webview
        except ImportError:  # nødløsning uden pywebview: Edge app-vindue som før
            if self.backend.ensure():
                open_edge_app(self.backend.url())
            return 0
        if sys.platform.startswith("win"):
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
            except Exception:
                pass
        # stemmen må tale uden klik (velkomsten), ligesom i Edge-vinduet
        # (miljøvariablen går forud for pywebviews egne argumenter, så dens standardflag gentages her)
        os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                              "--disable-features=ElasticOverscroll --autoplay-policy=no-user-gesture-required")
        self.window = webview.create_window("Jarvis", html=LOADING_HTML, width=1320, height=860, min_size=(720, 520),
                                            background_color=BG, hidden=self.hidden, text_select=True)
        self.window.events.closing += self._on_closing
        self.tray = self._tray()
        store = local_dir() / "webview"
        store.mkdir(parents=True, exist_ok=True)
        # private_mode=False + fast mappe: indstillinger, stemmevalg og mikrofon-tilladelse huskes mellem opstarter
        webview.start(self._load, private_mode=False, storage_path=str(store),
                      icon=str(icon_path()) if icon_path() else None)
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        lock.close()
        return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--stop" in argv:
        return 0 if Backend(jarvis_root()).shutdown() else 1
    return DesktopApp(hidden="--hidden" in argv).run()
