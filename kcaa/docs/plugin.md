# KiCad plugin

## Install

The setup scripts:

1. create `kcaa/.venv` and `pip install -e` the server into it;
2. install `anthropic` and `openai` into **KiCad's** Python (the chat loop runs inside KiCad);
3. link (or on Windows, junction/copy) `kicad_plugin/` into
   `…/KiCad/<version>/scripting/plugins/kcaa_plugin`;
4. write `python_path` (the venv interpreter) into the plugin settings.

| OS | Command | KiCad Python assumed at |
|---|---|---|
| Linux | `./kicad_plugin/setup_plugin.sh 9.0` | system `python3` |
| macOS | `./kicad_plugin/setup_plugin.sh 9.0` | `KiCad.app/Contents/Frameworks/Python.framework` |
| Windows | `kicad_plugin\setup_plugin.bat 9.0` | `C:\Program Files\KiCad\9.0\bin\python.exe` |

If the SDK install into KiCad's Python fails, run that interpreter's `-m pip install anthropic`
yourself.

## Using it

PCB Editor → **Tools ▸ External Plugins ▸ KiCad AI Assistant** (or the toolbar button).
The panel shows the open project; type a request, e.g.

- "Run DRC and group the violations by root cause."
- "Is L1 rated for the peak current of this 12 V → 5 V, 3 A buck at 570 kHz?"
- "What width does the 5 A input trace need on 2 oz outer copper with a 20 °C rise?"
- "Export Gerbers and a BOM." — asks for confirmation first.

**New chat** clears the history. **Settings** changes provider, model, effort, key and paths;
the server restarts on the next message.

## Settings

Stored as JSON in `~/.config/kcaa/settings.json` (Linux), `~/Library/Application Support/kcaa/`
(macOS) or `%APPDATA%\kcaa\` (Windows).

| Key | Default | Notes |
|---|---|---|
| `provider` | `anthropic` | or `openai` |
| `model` | `claude-opus-5-5` | `gpt-4o` when switching to OpenAI |
| `api_key` | empty | empty → `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` |
| `effort` | `high` | Anthropic `output_config.effort` |
| `max_iterations` | 25 | tool round-trips per message |
| `confirm_writes` | true | ask before export / autoroute tools |
| `python_path` | empty | interpreter with kcaa installed |
| `freerouting_jar`, `java_path` | empty, `java` | for `autoroute_board` |

On the Anthropic path, models that support it (Opus 5.5, Opus 5, Fable 5.x, Sonnet 5.5) are
called with server-side refusal fallbacks (`fallbacks: "default"`), so a request declined by
a safety classifier is retried on a suitable model instead of failing.

## Autorouting

`autoroute_board` exports a Specctra DSN from the live board, runs FreeRouting headless
(`java -jar freerouting.jar -de board.dsn -do board.ses -mp <passes>`), imports the session
and refreshes the view. The board is changed in memory only — save to keep it, or undo.
