# Connecting KiCad to Claude and Antigravity (Windows)

Two MCP servers, both talking to KiCad 9:

| Server | What it does | Start command |
|---|---|---|
| `kicad` ([KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server)) | Edits designs: place parts, wire schematics, route, pour copper | `node <clone>\dist\index.js` |
| `kcaa` (this repo) | Reads and checks: BOM, ERC/DRC summaries, exports, power calculators | `py -m kcaa` |

Install first: `py -m pip install -e .` in `kcaa\`, and `npm ci` + `npm run build` in the
KiCAD-MCP-Server clone (or its `setup-windows.ps1`).

Claude Desktop and Antigravity read the **same JSON shape**: copy the `mcpServers` block from
[claude_desktop_config.windows.example.json](claude_desktop_config.windows.example.json),
replace `YOUR_USERNAME` / `YOUR_KICAD_PROJECTS`, and double every `\` in paths.

## Claude Desktop

- File: `%APPDATA%\Claude\claude_desktop_config.json`, or **Settings ▸ Developer ▸ Edit Config**
  (opens the right file for Store installs too).
- Quit Claude fully (system tray) and reopen. The servers appear under the tools menu.

## Claude Code

```powershell
claude mcp add kcaa -s user -e KICAD_CLI="C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" -- py -m kcaa
claude mcp add kicad -s user -e PYTHONPATH="C:\Program Files\KiCad\9.0\bin\Lib\site-packages" -- node "C:\Users\YOUR_USERNAME\KiCAD-MCP-Server\dist\index.js"
claude mcp list
```

## Google Antigravity

- Agent panel **⋯ ▸ MCP Servers ▸ Manage MCP Servers ▸ View raw config**. This opens
  `mcp_config.json` under `%USERPROFILE%\.gemini\` (the exact subfolder has varied between
  releases; use the button rather than guessing). A workspace-only config can go in
  `.agents\mcp_config.json` in the project.
- Paste the same `mcpServers` block. The root key must be `mcpServers` (not `servers`) and each
  local server needs `command`; otherwise Antigravity reports no servers or
  "serverUrl or command must be specified".
- Save, then press **Refresh** in Manage MCP Servers.

## Check it works

Ask either app: "Use kcaa get_project_info, then run DRC and group the issues by cause."
If `kcaa` fails to start, run `py -m kcaa --version` in a terminal; if `kicad` fails, run
`node "<clone>\dist\index.js"` and read the error (usually the PYTHONPATH to KiCad's Python).
