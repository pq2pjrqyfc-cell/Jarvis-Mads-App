"""Simpel intern event-bus. UI'et abonnerer på tilstandsskift (standby/lytter/tænker/taler...)."""
from __future__ import annotations

import asyncio
from enum import Enum
from typing import Any


class AvatarState(str, Enum):
    STANDBY = "standby"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    WORKING = "working"
    APPROVAL = "approval"
    ERROR = "error"


class EventBus:
    def __init__(self) -> None:
        self._subs: set[asyncio.Queue] = set()
        self.state: AvatarState = AvatarState.STANDBY

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def publish(self, kind: str, **data: Any) -> None:
        if kind == "state":
            self.state = AvatarState(data["state"])
        msg = {"kind": kind, **data}
        for q in list(self._subs):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass

    def set_state(self, state: AvatarState) -> None:
        self.publish("state", state=state.value)
