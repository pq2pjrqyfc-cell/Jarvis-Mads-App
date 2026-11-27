import os
import socket

import pytest

# Testene må aldrig ramme den rigtige stemmeserver på PC'en (port 47801): brug altid en ledig port.
if not os.environ.get("JARVIS_TEST_KEEP_VOICE_PORT"):
    with socket.socket() as _s:
        _s.bind(("127.0.0.1", 0))
        os.environ["JARVIS_VOICE_PORT"] = str(_s.getsockname()[1])

from jarvis.config import Budget, Config, ModelSpec
from jarvis.core.factory import build
from jarvis.models.providers import Completion, OfflineProvider, ProviderError


class FakeProvider:
    """Deterministisk provider til tests. `script` er en liste af svar (str eller Exception)."""
    def __init__(self, name, script=None, available=True):
        self.name, self.script, self._avail, self.calls = name, list(script or []), available, []

    def available(self):
        return self._avail

    async def complete(self, system, messages, model, max_tokens=800):
        self.calls.append((model, messages[-1]["content"]))
        nxt = self.script.pop(0) if self.script else "ok"
        if isinstance(nxt, Exception):
            raise nxt
        return Completion(nxt, 100, 50)


def make_cfg(tmp_path, **budget):
    return Config(owner="Mads", data_dir=tmp_path, budget=Budget(**budget) if budget else Budget(), models=[
        ModelSpec("local/x", "local", "x", 0, 0, 0, ["chat"]),
        ModelSpec("cheap/a", "cheap", "a", 1, 0.3, 1.2, ["chat", "vision"]),
        ModelSpec("mid/b", "mid", "b", 1, 1.0, 5.0, ["chat", "vision"]),
        ModelSpec("strong/c", "strong", "c", 2, 3.0, 15.0, ["chat", "vision", "code"]),
        ModelSpec("offline/echo", "offline", "offline", 0, 0, 0, ["chat"]),
    ])


@pytest.fixture
def providers():
    return {"local": FakeProvider("local"), "cheap": FakeProvider("cheap"), "mid": FakeProvider("mid"),
            "strong": FakeProvider("strong"), "offline": OfflineProvider()}


@pytest.fixture
def jarvis(tmp_path, providers):
    return build(make_cfg(tmp_path), providers)


__all__ = ["FakeProvider", "make_cfg", "ProviderError"]
