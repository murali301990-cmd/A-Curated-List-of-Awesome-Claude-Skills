"""Agentic tool-call loop for the chat panel (Anthropic or OpenAI).

The loop: send the conversation + tool list -> if the model asks for tools, run them
(through the kcaa MCP server or a local handler), append the results, repeat until the
model answers in text or ``max_iterations`` is reached.

Both providers are reached through their official Python SDKs, imported lazily so the
plugin loads even when only one of them is installed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from . import tool_registry
from .settings import Settings

SYSTEM_PROMPT = """You are kcaa, an assistant embedded in KiCad, helping a hardware engineer \
review and finish PCB designs. Use the tools to look at the real project instead of guessing: \
start with get_project_info, cite reference designators and net names, and give numbers with \
units. Run checks (run_erc / run_drc) before claiming a design is clean. Export tools write files; \
only call them when the user asks for outputs. Be concise."""

# Models that accept the server-side refusal-fallback parameter.
FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5",
                   "claude-sonnet-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ToolExecutor(Protocol):
    def list_tools(self) -> list[dict]: ...
    def call_tool(self, name: str, arguments: dict) -> tuple[str, bool]: ...


EventFn = Callable[[str, Any], None]
ConfirmFn = Callable[[str, dict], bool]


@dataclass
class LocalTool:
    """A tool implemented inside the plugin (e.g. autorouting the live board)."""
    name: str
    description: str
    input_schema: dict
    handler: Callable[[dict], str]

    def as_mcp(self) -> dict:
        return {"name": self.name, "description": self.description, "inputSchema": self.input_schema}


@dataclass
class TurnResult:
    text: str
    iterations: int
    tool_calls: list[dict] = field(default_factory=list)
    stop_reason: str = ""


class LLMClient:
    def __init__(self, settings: Settings, executor: ToolExecutor,
                 local_tools: list[LocalTool] | None = None, sdk_client: Any = None,
                 system_prompt: str = SYSTEM_PROMPT):
        problems = settings.validate()
        if problems:
            raise ValueError("; ".join(problems))
        self.settings = settings
        self.executor = executor
        self.local_tools = {t.name: t for t in (local_tools or [])}
        self.system_prompt = system_prompt
        self._client = sdk_client
        self.messages: list[Any] = []

    # ---- setup -----------------------------------------------------------------------

    def _sdk(self):
        if self._client is not None:
            return self._client
        key = self.settings.resolved_api_key() or None
        base_url = self.settings.base_url or None
        if self.settings.provider == "anthropic":
            try:
                import anthropic
            except ImportError as exc:
                raise RuntimeError("Install the Anthropic SDK: pip install anthropic") from exc
            self._client = anthropic.Anthropic(api_key=key, base_url=base_url)
        else:
            try:
                import openai
            except ImportError as exc:
                raise RuntimeError("Install the OpenAI SDK: pip install openai") from exc
            self._client = openai.OpenAI(api_key=key, base_url=base_url)
        return self._client

    def all_tools(self) -> list[dict]:
        return self.executor.list_tools() + [t.as_mcp() for t in self.local_tools.values()]

    def reset(self) -> None:
        self.messages = []

    # ---- tool execution --------------------------------------------------------------

    def _run_tool(self, name: str, args: dict, on_event: EventFn, confirm: ConfirmFn | None) -> tuple[str, bool]:
        on_event("tool_call", {"name": name, "arguments": args})
        if (self.settings.confirm_writes and confirm and tool_registry.needs_confirmation(name)
                and not confirm(name, args)):
            text, is_error = "The user declined to run this tool.", True
        else:
            try:
                if name in self.local_tools:
                    text, is_error = self.local_tools[name].handler(args), False
                else:
                    text, is_error = self.executor.call_tool(name, args)
            except Exception as exc:  # report to the model instead of aborting the turn
                text, is_error = f"{type(exc).__name__}: {exc}", True
        on_event("tool_result", {"name": name, "is_error": is_error, "text": text})
        return text, is_error

    # ---- main entry ------------------------------------------------------------------

    def send(self, user_text: str, on_event: EventFn | None = None,
             confirm: ConfirmFn | None = None) -> TurnResult:
        on_event = on_event or (lambda kind, data: None)
        if self.settings.provider == "anthropic":
            result = self._send_anthropic(user_text, on_event, confirm)
        else:
            result = self._send_openai(user_text, on_event, confirm)
        on_event("done", result)
        return result

    # ---- Anthropic -------------------------------------------------------------------

    def _anthropic_create(self, tools: list[dict]):
        s = self.settings
        kwargs = dict(model=s.model, max_tokens=s.max_tokens, system=self.system_prompt,
                      tools=tools, messages=self.messages,
                      output_config={"effort": s.effort})
        client = self._sdk()
        if s.model in FALLBACK_MODELS:
            # If a safety classifier declines, the server retries on a suitable model.
            return client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
        return client.messages.create(**kwargs)

    def _send_anthropic(self, user_text: str, on_event: EventFn, confirm: ConfirmFn | None) -> TurnResult:
        tools = tool_registry.to_anthropic(self.all_tools())
        self.messages.append({"role": "user", "content": user_text})
        calls: list[dict] = []
        response = None
        for i in range(1, self.settings.max_iterations + 1):
            response = self._anthropic_create(tools)
            # Keep every block (thinking, text, tool_use) - required for the next request.
            self.messages.append({"role": "assistant", "content": response.content})
            text = "".join(b.text for b in response.content if b.type == "text")
            if text:
                on_event("text", text)

            if response.stop_reason == "pause_turn":
                continue
            if response.stop_reason != "tool_use":
                note = {"refusal": "\n[The model declined this request.]",
                        "max_tokens": "\n[Response truncated: max_tokens reached.]"}.get(
                            response.stop_reason, "")
                return TurnResult(text + note, i, calls, response.stop_reason or "")

            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                args = block.input if isinstance(block.input, dict) else {}
                out, is_err = self._run_tool(block.name, args, on_event, confirm)
                calls.append({"name": block.name, "arguments": args, "is_error": is_err})
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": out, "is_error": is_err})
            # All results for one assistant turn go back in a single user message.
            self.messages.append({"role": "user", "content": results})

        return TurnResult("[Stopped: reached the tool-call iteration limit.]",
                          self.settings.max_iterations, calls, "max_iterations")

    # ---- OpenAI ----------------------------------------------------------------------

    def _send_openai(self, user_text: str, on_event: EventFn, confirm: ConfirmFn | None) -> TurnResult:
        tools = tool_registry.to_openai(self.all_tools())
        if not self.messages:
            self.messages.append({"role": "system", "content": self.system_prompt})
        self.messages.append({"role": "user", "content": user_text})
        calls: list[dict] = []
        client = self._sdk()
        for i in range(1, self.settings.max_iterations + 1):
            resp = client.chat.completions.create(model=self.settings.model, messages=self.messages,
                                                  tools=tools)
            choice = resp.choices[0]
            msg = choice.message
            entry: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
            if msg.tool_calls:
                entry["tool_calls"] = [
                    {"id": tc.id, "type": "function",
                     "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in msg.tool_calls
                ]
            self.messages.append(entry)
            if msg.content:
                on_event("text", msg.content)
            if not msg.tool_calls:
                return TurnResult(msg.content or "", i, calls, choice.finish_reason or "")
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                out, is_err = self._run_tool(tc.function.name, args, on_event, confirm)
                calls.append({"name": tc.function.name, "arguments": args, "is_error": is_err})
                self.messages.append({"role": "tool", "tool_call_id": tc.id, "content": out})
        return TurnResult("[Stopped: reached the tool-call iteration limit.]",
                          self.settings.max_iterations, calls, "max_iterations")
