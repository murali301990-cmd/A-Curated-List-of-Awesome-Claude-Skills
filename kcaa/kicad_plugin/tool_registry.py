"""Tool metadata: categories, which tools need user confirmation, and schema conversion
from MCP tool definitions to the Anthropic / OpenAI tool formats."""

from __future__ import annotations

CATEGORIES: dict[str, tuple[str, ...]] = {
    "project": ("set_project", "get_project_info", "list_project_files"),
    "schematic": ("list_components", "get_component", "list_net_labels", "generate_bom"),
    "pcb": ("get_board_summary", "list_footprints"),
    "checks": ("run_erc", "run_drc"),
    "export": ("export_gerbers", "export_bom_csv", "export_netlist", "export_schematic_pdf"),
    "calculators": ("trace_width", "trace_current", "voltage_divider", "buck_converter",
                    "led_resistor"),
    "plugin": ("autoroute_board",),
}

# Tools that write files or change the board; the chat panel asks before running them.
CONFIRM_TOOLS = frozenset(CATEGORIES["export"] + CATEGORIES["plugin"])


def category_of(name: str) -> str:
    for cat, names in CATEGORIES.items():
        if name in names:
            return cat
    return "other"


def needs_confirmation(name: str) -> bool:
    return name in CONFIRM_TOOLS


def _schema(tool: dict) -> dict:
    schema = dict(tool.get("inputSchema") or tool.get("input_schema") or {})
    schema.setdefault("type", "object")
    schema.setdefault("properties", {})
    schema.pop("title", None)
    return schema


def to_anthropic(tools: list[dict]) -> list[dict]:
    return [{"name": t["name"], "description": t.get("description") or t["name"],
             "input_schema": _schema(t)} for t in tools]


def to_openai(tools: list[dict]) -> list[dict]:
    return [{"type": "function",
             "function": {"name": t["name"], "description": t.get("description") or t["name"],
                          "parameters": _schema(t)}} for t in tools]


def grouped(tools: list[dict]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for t in tools:
        out.setdefault(category_of(t["name"]), []).append(t["name"])
    return out
