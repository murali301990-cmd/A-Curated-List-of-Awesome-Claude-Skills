"""Start/stop the kcaa MCP server as a subprocess and talk to it over stdio.

This is a deliberately small, synchronous MCP client (newline-delimited JSON-RPC 2.0)
so the plugin does not need asyncio or the ``mcp`` package inside KiCad's Python.
"""

from __future__ import annotations

import itertools
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2025-06-18"
REPO_ROOT = Path(__file__).resolve().parent.parent


class MCPError(RuntimeError):
    pass


class ServerManager:
    def __init__(self, python: str | None = None, project_dir: str | None = None,
                 extra_env: dict[str, str] | None = None, timeout: float = 120.0):
        self.python = python or sys.executable
        self.project_dir = project_dir
        self.extra_env = extra_env or {}
        self.timeout = timeout
        self._proc: subprocess.Popen | None = None
        self._ids = itertools.count(1)
        self._pending: dict[int, queue.Queue] = {}
        self._lock = threading.Lock()
        self._stderr_tail: list[str] = []
        self.server_info: dict = {}
        self._tools_cache: list[dict] | None = None

    # ---- lifecycle -------------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def command(self) -> list[str]:
        cmd = [self.python, "-m", "kcaa"]
        if self.project_dir:
            cmd += ["--project", self.project_dir]
        return cmd

    def start(self) -> dict:
        if self.running:
            return self.server_info
        env = os.environ.copy()
        # Let `python -m kcaa` work from a source checkout without pip install.
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(REPO_ROOT), env.get("PYTHONPATH")]))
        env.update(self.extra_env)
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        self._proc = subprocess.Popen(
            self.command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1, env=env, creationflags=flags,
        )
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        result = self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "kcaa-kicad-plugin", "version": "0.1.0"},
        })
        self.notify("notifications/initialized")
        self.server_info = result
        return result

    def stop(self) -> None:
        proc, self._proc = self._proc, None
        self._tools_cache = None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=3)
        except Exception:
            proc.kill()
        with self._lock:
            for q in self._pending.values():
                q.put({"error": {"message": "server stopped"}})
            self._pending.clear()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()

    # ---- I/O -------------------------------------------------------------------------

    def _read_stdout(self) -> None:
        proc = self._proc
        assert proc and proc.stdout
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg_id = msg.get("id")
            if msg_id is None or "method" in msg:
                continue  # server notifications/requests are ignored by this minimal client
            with self._lock:
                q = self._pending.pop(msg_id, None)
            if q:
                q.put(msg)
        with self._lock:
            for q in self._pending.values():
                q.put({"error": {"message": "server exited: " + self.stderr_tail()}})
            self._pending.clear()

    def _read_stderr(self) -> None:
        proc = self._proc
        assert proc and proc.stderr
        for line in proc.stderr:
            self._stderr_tail.append(line.rstrip())
            del self._stderr_tail[:-50]

    def stderr_tail(self) -> str:
        return "\n".join(self._stderr_tail[-20:])

    def _send(self, payload: dict) -> None:
        if not self.running or not self._proc or not self._proc.stdin:
            raise MCPError("kcaa server is not running. " + self.stderr_tail())
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()

    def notify(self, method: str, params: dict | None = None) -> None:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)

    def request(self, method: str, params: dict | None = None) -> dict:
        msg_id = next(self._ids)
        q: queue.Queue = queue.Queue(maxsize=1)
        with self._lock:
            self._pending[msg_id] = q
        self._send({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}})
        try:
            reply = q.get(timeout=self.timeout)
        except queue.Empty:
            with self._lock:
                self._pending.pop(msg_id, None)
            raise MCPError(f"Timed out waiting for {method}")
        if "error" in reply:
            raise MCPError(reply["error"].get("message", str(reply["error"])))
        return reply.get("result", {})

    # ---- MCP helpers -----------------------------------------------------------------

    def list_tools(self, refresh: bool = False) -> list[dict]:
        if self._tools_cache is None or refresh:
            tools: list[dict] = []
            cursor = None
            while True:
                res = self.request("tools/list", {"cursor": cursor} if cursor else {})
                tools += res.get("tools", [])
                cursor = res.get("nextCursor")
                if not cursor:
                    break
            self._tools_cache = tools
        return self._tools_cache

    def call_tool(self, name: str, arguments: dict | None = None) -> tuple[str, bool]:
        """Call a tool; returns (text, is_error)."""
        res = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        parts = []
        for block in res.get("content", []):
            if block.get("type") == "text":
                parts.append(block.get("text", ""))
            else:
                parts.append(f"[{block.get('type')} content omitted]")
        if not parts and "structuredContent" in res:
            parts.append(json.dumps(res["structuredContent"]))
        return "\n".join(parts), bool(res.get("isError"))
