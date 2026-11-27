# Architecture

```
 ┌──────────────── KiCad (pcbnew Python) ────────────────┐
 │  ui/chat_panel.py ──► llm_client.py ──► Anthropic /    │
 │        ▲                   │             OpenAI SDK    │
 │        │ confirm           │ tool calls                │
 │        │                   ▼                           │
 │  context_bridge.py   server_manager.py ─┐  autorouter  │
 │  (open board path)   (stdio JSON-RPC)   │  (live board)│
 └─────────────────────────────────────────┼──────────────┘
                                           │ stdin/stdout
                         ┌─────────────────▼──────────────────┐
                         │  kcaa MCP server (venv Python)     │
                         │  server.py → tools/ resources/     │
                         │  prompts/    context.py config.py  │
                         │  utils/sexpr.py  utils/kicad_cli.py│
                         └─────────────────┬──────────────────┘
                                           │ files / subprocess
                              .kicad_sch .kicad_pcb  kicad-cli
```

## Why two processes

KiCad ships its own Python, which usually lacks the `mcp` package and may be older. The
server runs in a separate interpreter (a venv) and the plugin speaks MCP to it over stdio
with a small synchronous client in `server_manager.py` — no asyncio inside wxPython.
The same server works unchanged with any external MCP client.

## Server

- `server.py` builds an `MCPServer` (mcp ≥ 2) or `FastMCP` (mcp 1.x) and registers every
  tool through a proxy that converts expected exceptions into `ToolError`, so the model sees
  the reason (mcp ≥ 2 otherwise hides exception text).
- Every tool module exposes plain functions plus `register(mcp)`; the functions are tested
  directly without MCP.
- `context.py` holds the single active `ProjectContext` (project dir, `.kicad_pro`,
  `.kicad_sch`, `.kicad_pcb`, output dir).
- `utils/sexpr.py` is a dependency-free S-expression parser; schematic parsing follows
  `(sheet … (property "Sheetfile" …))` to cover hierarchical designs.
- `utils/kicad_cli.py` runs `kicad-cli` with captured output; `config.py` finds it.

## Plugin

- `llm_client.py` runs a manual tool-use loop: the tools come from the MCP server
  (`tools/list`) plus local tools (autorouting) that need the live board. Tools listed in
  `tool_registry.CONFIRM_TOOLS` go through the UI's confirm callback first. Tool exceptions
  are returned to the model as error results rather than ending the turn.
- The loop runs on a worker thread; `pcbnew` calls and dialogs are marshalled to the GUI
  thread with `wx.CallAfter` and a `threading.Event`.
