from pathlib import Path

from fastapi.testclient import TestClient

from jarvis.server.app import create_app
from jarvis.voice.tts import PiperTTS


def test_clean_text_for_speech():
    t = PiperTTS.clean("**Hej** se https://x.dk og ```kode``` # slut")
    assert t == "Hej se linket og slut"


def test_finds_danish_voice(tmp_path, monkeypatch):
    d = tmp_path / "piper"
    (d / "voices").mkdir(parents=True)
    (d / "piper.exe").write_text("")
    (d / "voices" / "en_US-x.onnx").write_text("")
    (d / "voices" / "da_DK-talesyntese-medium.onnx").write_text("")
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("PIPER_PATH", raising=False)
    monkeypatch.delenv("PIPER_VOICE", raising=False)
    t = PiperTTS()
    assert t.available and t.voice.name.startswith("da_DK")


def test_tts_endpoint_404_without_piper(jarvis, monkeypatch, tmp_path):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("PIPER_PATH", raising=False)
    c = TestClient(create_app(jarvis))
    h = {"Authorization": f"Bearer {jarvis.token}"}
    assert c.post("/api/tts", json={"text": "hej"}, headers=h).status_code == 404
    assert c.get("/api/tts/info", headers=h).json()["available"] is False
