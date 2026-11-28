# kcaa — KiCad AI Assistant

An [MCP](https://modelcontextprotocol.io) server that lets an LLM inspect, check and export
KiCad projects, plus a KiCad action plugin that puts a chat panel inside the PCB editor.

- **Use it from any MCP client** (Claude Desktop, Claude Code, …): point the client at `kcaa`.
- **Or use it inside KiCad**: the plugin starts the server, runs the agent loop against
  Anthropic or OpenAI, and asks before any tool that writes files or changes the board.

```
kcaa/
├── main.py                  # MCP server entry point
├── pyproject.toml           # Package metadata and dependencies
├── run_tests.py             # Test runner script
├── kcaa/                    # MCP server package
│   ├── server.py            # Server setup and tool registration
│   ├── config.py            # Configuration and KiCad path detection
│   ├── context.py           # Request context management
│   ├── tools/               # All MCP tool implementations
│   ├── resources/           # MCP resource handlers
│   ├── prompts/             # MCP prompt templates
│   └── utils/               # Utility functions
├── kicad_plugin/            # KiCad action plugin
│   ├── __init__.py          # Plugin entry point (KiCadAIPlugin)
│   ├── server_manager.py    # Start/stop the kcaa subprocess
│   ├── llm_client.py        # Agentic tool-call loop (OpenAI / Anthropic)
│   ├── context_bridge.py    # Collect active project paths from KiCad
│   ├── settings.py          # Load/save plugin settings
│   ├── autorouter.py        # FreeRouting integration
│   ├── tool_registry.py     # Tool metadata and categorization
│   ├── setup_plugin.sh      # Linux/macOS setup script
│   ├── setup_plugin.ps1     # Windows PowerShell setup script
│   ├── setup_plugin.bat     # Windows batch setup script
│   └── ui/                  # wxPython chat panel and settings dialog
├── docs/                    # Feature documentation
└── tests/                   # Unit tests
```

## Requirements

- Python 3.10+, `mcp>=1.2` (both the 1.x `FastMCP` and 2.x `MCPServer` APIs are supported)
- KiCad 8+ for `kicad-cli` ERC, DRC and CSV BOM; KiCad 7 covers Gerber/drill/netlist/PDF
  exports. Use the same KiCad version that saved the project. Parsing tools work without KiCad.
- Plugin only: `anthropic` and/or `openai` installed in **KiCad's** Python; Java 17+ and the
  FreeRouting jar for autorouting.

## Quick start — MCP server

```bash
cd kcaa
pip install -e .
kcaa --project /path/to/board.kicad_pro          # or: python main.py --project ...
```

Claude Desktop / Claude Code config:

```json
{
  "mcpServers": {
    "kcaa": {
      "command": "kcaa",
      "args": ["--project", "/path/to/board.kicad_pro"],
      "env": { "KICAD_CLI": "/usr/bin/kicad-cli" }
    }
  }
}
```

Claude Desktop on Windows (`%APPDATA%\Claude\claude_desktop_config.json`, or Settings ▸
Developer ▸ Edit Config): see [docs/claude_desktop_config.windows.example.json](docs/claude_desktop_config.windows.example.json),
which registers kcaa (as `py -m kcaa`) together with KiCAD-MCP-Server. Double every `\` in JSON paths.

Claude Code one-liner: `claude mcp add kcaa -- kcaa --project /path/to/board.kicad_pro`

## Quick start — KiCad plugin

```bash
./kicad_plugin/setup_plugin.sh 9.0          # Linux / macOS
kicad_plugin\setup_plugin.bat 9.0           # Windows
```

Restart KiCad → PCB Editor → **Tools ▸ External Plugins ▸ KiCad AI Assistant**.
Set `ANTHROPIC_API_KEY` (or `OPENAI_API_KEY`) or enter a key under **Settings**.

## Tools

| Category | Tools |
|---|---|
| Project | `set_project`, `get_project_info`, `list_project_files` |
| Schematic | `list_components`, `get_component`, `list_net_labels`, `generate_bom` |
| PCB | `get_board_summary`, `list_footprints` |
| Checks (kicad-cli) | `run_erc`, `run_drc` |
| Export (kicad-cli) | `export_gerbers`, `export_bom_csv`, `export_netlist`, `export_schematic_pdf` |
| Calculators | `trace_width` (IPC-2221), `trace_current`, `voltage_divider`, `buck_converter`, `led_resistor` |
| Plugin only | `autoroute_board` (FreeRouting on the live board) |

Resources: `kicad://project/info`, `kicad://schematic/components`, `kicad://schematic/bom`,
`kicad://pcb/summary`. Prompts: `design_review`, `power_stage_review`, `fab_release_checklist`.

See [docs/clients.md](docs/clients.md) (Claude Desktop, Claude Code, Antigravity), [docs/tools.md](docs/tools.md), [docs/plugin.md](docs/plugin.md) and
[docs/architecture.md](docs/architecture.md).

## Configuration

| Variable | Meaning |
|---|---|
| `KICAD_CLI` | Full path to `kicad-cli` (otherwise PATH and standard install dirs are searched) |
| `KCAA_PROJECT_DIR` | Default project when `--project` / `set_project` is not used |
| `KCAA_OUTPUT_DIR` | Output folder name inside the project (default `kcaa_out`) |
| `KCAA_READ_ONLY` | `1` disables all export tools |
| `KCAA_SETTINGS` | Plugin settings file location |

## Tests

```bash
python run_tests.py -v
```

The suite uses a small buck-converter fixture project (hierarchical schematic + 2-layer
board), mocks `kicad-cli`, fakes the LLM SDKs, and spawns the real server over stdio for an
end-to-end check.
