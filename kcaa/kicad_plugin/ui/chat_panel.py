"""Chat window (wxPython). The LLM loop runs on a worker thread; UI updates go through
wx.CallAfter, and write-tool confirmations block the worker until the user answers."""

from __future__ import annotations

import json
import threading

import wx  # type: ignore

from .. import autorouter, context_bridge, settings as settings_mod
from ..llm_client import LLMClient, LocalTool
from ..server_manager import ServerManager
from .settings_dialog import edit_settings


class ChatFrame(wx.Frame):
    def __init__(self, parent=None):
        super().__init__(parent, title="KiCad AI Assistant", size=(640, 720))
        self.settings = settings_mod.load()
        self.server: ServerManager | None = None
        self.client: LLMClient | None = None
        self._busy = False

        panel = wx.Panel(self)
        self.log = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
        self.input = wx.TextCtrl(panel, style=wx.TE_PROCESS_ENTER | wx.TE_MULTILINE, size=(-1, 70))
        self.send_btn = wx.Button(panel, label="Send")
        new_btn = wx.Button(panel, label="New chat")
        settings_btn = wx.Button(panel, label="Settings")
        self.status = wx.StaticText(panel, label="")

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        for b in (self.send_btn, new_btn, settings_btn):
            buttons.Add(b, 0, wx.RIGHT, 6)
        buttons.Add(self.status, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 6)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.log, 1, wx.EXPAND | wx.ALL, 6)
        sizer.Add(self.input, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        sizer.Add(buttons, 0, wx.EXPAND | wx.ALL, 6)
        panel.SetSizer(sizer)

        self.send_btn.Bind(wx.EVT_BUTTON, self.on_send)
        new_btn.Bind(wx.EVT_BUTTON, self.on_new_chat)
        settings_btn.Bind(wx.EVT_BUTTON, self.on_settings)
        self.input.Bind(wx.EVT_KEY_DOWN, self.on_key)
        self.Bind(wx.EVT_CLOSE, self.on_close)

        self.append("system", "Project:\n" + context_bridge.describe_for_prompt())

    # ---- helpers ---------------------------------------------------------------------

    def append(self, who: str, text: str) -> None:
        colours = {"you": wx.Colour(30, 90, 200), "assistant": wx.BLACK,
                   "tool": wx.Colour(110, 110, 110), "error": wx.RED, "system": wx.Colour(0, 120, 0)}
        self.log.SetDefaultStyle(wx.TextAttr(colours.get(who, wx.BLACK)))
        self.log.AppendText(f"\n[{who}] {text}\n")

    def set_busy(self, busy: bool, msg: str = "") -> None:
        self._busy = busy
        self.send_btn.Enable(not busy)
        self.status.SetLabel(msg)

    def _ensure_client(self) -> LLMClient:
        if self.client:
            return self.client
        project = context_bridge.active_project()
        self.server = ServerManager(python=self.settings.python_path or None,
                                    project_dir=project.get("project_dir"))
        self.server.start()
        local = [LocalTool(
            name="autoroute_board",
            description="Autoroute the open board with FreeRouting and import the result. "
                        "Changes copper on the live board; save afterwards to keep it.",
            input_schema={"type": "object",
                          "properties": {"passes": {"type": "integer", "minimum": 1, "maximum": 200}}},
            handler=self._autoroute,
        )]
        self.client = LLMClient(self.settings, self.server, local_tools=local)
        return self.client

    def _autoroute(self, args: dict) -> str:
        done = threading.Event()
        box: dict = {}

        def run():  # pcbnew must be touched from the GUI thread
            try:
                box["text"] = autorouter.autoroute(self.settings.freerouting_jar, self.settings.java_path,
                                                   passes=int(args.get("passes", 20))).as_text()
            except Exception as exc:
                box["text"] = f"Autoroute failed: {exc}"
            done.set()
        wx.CallAfter(run)
        done.wait()
        return box["text"]

    def _confirm(self, name: str, args: dict) -> bool:
        done = threading.Event()
        box = {"ok": False}

        def ask():
            box["ok"] = wx.MessageBox(f"Allow the assistant to run {name}?\n\n{json.dumps(args, indent=2)}",
                                      "kcaa - confirm", wx.YES_NO | wx.ICON_QUESTION, self) == wx.YES
            done.set()
        wx.CallAfter(ask)
        done.wait()
        return box["ok"]

    def _on_event(self, kind: str, data) -> None:
        if kind == "text":
            wx.CallAfter(self.append, "assistant", data)
        elif kind == "tool_call":
            wx.CallAfter(self.append, "tool", f"{data['name']}({json.dumps(data['arguments'])})")
            wx.CallAfter(self.status.SetLabel, f"Running {data['name']}...")
        elif kind == "tool_result" and data["is_error"]:
            wx.CallAfter(self.append, "error", f"{data['name']}: {data['text'][:500]}")

    # ---- events ----------------------------------------------------------------------

    def on_key(self, evt):
        if evt.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and not evt.ShiftDown():
            self.on_send(None)
        else:
            evt.Skip()

    def on_send(self, _evt):
        text = self.input.GetValue().strip()
        if not text or self._busy:
            return
        self.input.Clear()
        self.append("you", text)
        self.set_busy(True, "Thinking...")
        threading.Thread(target=self._worker, args=(text,), daemon=True).start()

    def _worker(self, text: str) -> None:
        try:
            client = self._ensure_client()
            result = client.send(text, on_event=self._on_event, confirm=self._confirm)
            msg = f"{len(result.tool_calls)} tool call(s)"
        except Exception as exc:
            wx.CallAfter(self.append, "error", f"{type(exc).__name__}: {exc}")
            msg = "Error"
        wx.CallAfter(self.set_busy, False, msg)

    def on_new_chat(self, _evt):
        if self.client:
            self.client.reset()
        self.log.Clear()
        self.append("system", "New conversation.\n" + context_bridge.describe_for_prompt())

    def on_settings(self, _evt):
        new = edit_settings(self, self.settings)
        if new:
            self.settings = new
            self.shutdown()  # rebuild client/server with the new settings on next send

    def shutdown(self):
        if self.server:
            self.server.stop()
        self.server, self.client = None, None

    def on_close(self, evt):
        self.shutdown()
        evt.Skip()
