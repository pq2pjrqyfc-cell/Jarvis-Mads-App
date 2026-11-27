"""Skrivebordsappen (Jarvis.exe): finder kernen, starter/stopper den pænt og holder sig let til PyInstaller."""
import ast
import socket
import threading
import time
from pathlib import Path

import uvicorn
from fastapi.testclient import TestClient

from jarvis.desktopapp import app as dapp
from jarvis.server.app import create_app


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_desktop_module_is_lightweight():
    """Jarvis.exe skal kunne bygges uden FastAPI/torch: appen må kun importere stdlib + vindue/bakke."""
    src = Path(dapp.__file__).read_text(encoding="utf-8")
    mods = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module.split(".")[0])
    assert not mods & {"jarvis", "fastapi", "uvicorn", "httpx", "torch", "yaml"}, mods


def test_paths_and_url(tmp_path, monkeypatch):
    root = tmp_path / "Jarvis"
    (root / "config").mkdir(parents=True)
    (root / "config" / "jarvis.yaml").write_text("owner: Mads\ndata_dir: mine_data  # kommentar\n", encoding="utf-8")
    monkeypatch.delenv("JARVIS_DATA_DIR", raising=False)
    monkeypatch.setenv("JARVIS_HOME", str(root))
    assert dapp.jarvis_root() == root
    assert dapp.data_dir(root) == root / "mine_data"
    b = dapp.Backend(root)
    assert b.url() is None and not b.running()  # ingen port/token endnu
    (root / "mine_data").mkdir()
    (root / "mine_data" / "port").write_text("47800")
    (root / "mine_data" / "api_token").write_text("hemmelig\n")
    assert b.url() == "http://127.0.0.1:47800/?token=hemmelig"


def test_jarvis_path_file_next_to_exe(tmp_path, monkeypatch):
    monkeypatch.delenv("JARVIS_HOME", raising=False)
    monkeypatch.setattr(dapp, "app_dir", lambda: tmp_path)
    (tmp_path / "jarvis_path.txt").write_text('"C:\\Users\\Mads\\OneDrive\\Jarvis AI APP\\Jarvis"\r\n', encoding="utf-8")
    assert str(dapp.jarvis_root()).endswith("Jarvis AI APP\\Jarvis")


def test_shutdown_endpoint_requires_token_and_server(jarvis):
    app = create_app(jarvis)
    c, h = TestClient(app), {"Authorization": f"Bearer {jarvis.token}"}
    assert c.post("/api/system/shutdown").status_code == 401
    assert c.post("/api/system/shutdown", headers=h).status_code == 409  # ikke startet via python -m jarvis


def test_backend_detects_and_stops_running_core(jarvis, tmp_path, monkeypatch):
    port = _free_port()
    app = create_app(jarvis)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    app.state.uv_server = server
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if dapp.healthy(port, 0.3):
            break
        time.sleep(0.05)
    data = tmp_path / "desk"
    data.mkdir()
    (data / "port").write_text(str(port))
    (data / "api_token").write_text(jarvis.token)
    monkeypatch.setenv("JARVIS_DATA_DIR", str(data))
    b = dapp.Backend(tmp_path)
    assert b.running()
    assert b.ensure(timeout=1)          # kører allerede: starter ikke en ny
    assert b.shutdown(wait=10)
    t.join(5)
    assert not t.is_alive() and not b.running()


def test_single_instance(monkeypatch):
    monkeypatch.setattr(dapp, "SINGLE_PORT", _free_port())
    shown = threading.Event()
    first = dapp.claim_single_instance(shown.set)
    assert first is not None
    try:
        assert dapp.claim_single_instance(lambda: None) is None  # nr. 2 beder nr. 1 om at vise sig
        assert shown.wait(3)
    finally:
        first.close()


def test_installer_files_present():
    root = Path(__file__).resolve().parents[1]
    iss = (root / "scripts" / "installer" / "jarvis.iss").read_text(encoding="utf-8")
    assert "PrivilegesRequired=lowest" in iss and "--hidden" in iss and "Danish.isl" in iss
    bat = (root / "scripts" / "build_desktop.bat").read_bytes()
    assert b"\r\n" in bat and b"PyInstaller" in bat and b"secrets" not in bat
    assert (root / "ui" / "assets" / "jarvis.ico").stat().st_size > 1000
