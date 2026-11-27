"""Jarvis må ikke høre sig selv, når "lyt efter" er slået til."""
from pathlib import Path

JS = (Path(__file__).resolve().parents[1] / "ui" / "voice.js").read_text(encoding="utf-8")


def test_mic_is_deaf_while_and_just_after_speaking():
    assert "_deaf()" in JS and "_startTalk(text)" in JS and "this._endTalk()" in JS
    # speak() gør mikrofonen døv, før stemmen overhovedet hentes
    speak = JS[JS.index("async speak(text)"):JS.index("async _play(buf)")]
    assert speak.index("_startTalk") < speak.index("this.tts(parts[0])")


def test_both_listen_modes_ignore_own_voice():
    browser = JS[JS.index("_listenWake() {"):JS.index("async speak(text)")]
    assert "this._deaf() || this._isEcho(t)" in browser
    local = JS[JS.index("async _localWake()"):JS.index("pushToTalk()")]
    assert "this._isEcho(t)" in local and "r?.owner !== false" in local


def test_recording_is_discarded_if_jarvis_starts_talking():
    utt = JS[JS.index("async _utterance("):JS.index("async _localPTT()")]
    assert "echo = true" in utt and "!spoke || echo" in utt
