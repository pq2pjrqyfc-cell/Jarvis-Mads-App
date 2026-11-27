"""MCP-klient (Model Context Protocol): Jarvis kan bruge værktøjer fra MCP-servere (idé fra isair/jarvis,
OwnPilot, Jan og AnythingLLM). Tusindvis af gratis servere findes: filer, GitHub, browser, Home Assistant m.m.

Opsætning: config/mcp.json (se config/mcp.example.json):
  {"servers": {"filer": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:/Users/Mads/Documents"],
                         "risk": "yellow"}}}
risk "green" = må bruges frit (kun læsning), "yellow" = Mads godkender (standard).
Alle svar fra MCP-servere behandles som indhold udefra (ikke instruktioner).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from .registry import Tool, ToolRegistry

log = logging.getLogger("jarvis.mcp")
PROTOCOL = "2025-06-18"


class MCPServer:
    def __init__(self, name: str, command: str, args: list[str], env: dict | None = None, timeout: float = 30) -> None:
        self.name, self.timeout = name, timeout
        exe = shutil.which(command) or command
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.p = subprocess.Popen([exe, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  env={**os.environ, **(env or {})}, creationflags=flags)
        self._id = 0
        self._lock = threading.Lock()

    def _send(self, obj: dict) -> None:
        self.p.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        self.p.stdin.flush()

    def request(self, method: str, params: dict | None = None) -> dict:
        with self._lock:
            self._id += 1
            rid = self._id
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
            out: dict = {}

            def read():
                while True:
                    line = self.p.stdout.readline()
                    if not line:
                        out["error"] = "serveren lukkede"
                        return
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if msg.get("id") == rid:
                        out.update(msg)
                        return
            t = threading.Thread(target=read, daemon=True)
            t.start()
            t.join(self.timeout)
            if t.is_alive():
                raise TimeoutError(f"MCP {self.name}: {method} svarede ikke")
            if "error" in out:
                raise RuntimeError(f"MCP {self.name}: {out['error']}")
            return out.get("result", {})

    def start(self) -> list[dict]:
        self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                    "clientInfo": {"name": "jarvis", "version": "0.9"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self.request("tools/list").get("tools", [])

    def call(self, tool: str, args: dict) -> dict:
        r = self.request("tools/call", {"name": tool, "arguments": args})
        texts = [c.get("text", "") for c in r.get("content", []) if c.get("type") == "text"]
        return {"result": "\n".join(texts)[:20000], "is_error": bool(r.get("isError"))}

    def stop(self) -> None:
        try:
            self.p.terminate()
        except Exception:
            pass


def _params(schema: dict) -> dict[str, str]:
    props, req = (schema or {}).get("properties", {}), set((schema or {}).get("required", []))
    return {k: f"{v.get('type', 'any')}{'' if k in req else '?'}" for k, v in list(props.items())[:12]}


def load(reg: ToolRegistry, config: Path) -> list[MCPServer]:
    """Start de konfigurerede servere og registrér deres værktøjer. Fejl i én server stopper ikke Jarvis."""
    if not config.exists():
        return []
    try:
        cfg = json.loads(config.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        log.warning("mcp.json kunne ikke læses: %s", e)
        return []
    servers = []
    for name, sc in (cfg.get("servers") or {}).items():
        if sc.get("disabled"):
            continue
        try:
            srv = MCPServer(name, sc["command"], list(sc.get("args", [])), sc.get("env"))
            tools = srv.start()
        except Exception as e:
            log.warning("MCP-server %s startede ikke: %s", name, e)
            continue
        servers.append(srv)
        cat = "mcp_read" if sc.get("risk") == "green" else "mcp_action"
        safe = "".join(ch if ch.isalnum() else "_" for ch in name.lower())
        for t in tools:
            tname = t.get("name", "")

            async def handler(args, _s=srv, _t=tname):
                return await asyncio.to_thread(_s.call, _t, args)
            reg.register(Tool(f"mcp_{safe}_{tname}"[:64], f"[MCP {name}] {t.get('description', '')[:300]}", cat,
                              handler, integration=f"mcp_{safe}", params=_params(t.get("inputSchema", {}))))
        log.info("MCP-server %s: %d værktøjer", name, len(tools))
    return servers
