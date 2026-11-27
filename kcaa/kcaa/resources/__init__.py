"""MCP resources: read-only views of the active project, addressable by URI."""

from __future__ import annotations

import json

from kcaa.tools import pcb, project, schematic


def project_info() -> str:
    return json.dumps(project.get_project_info(), indent=2)


def schematic_components() -> str:
    return json.dumps(schematic.list_components(), indent=2)


def schematic_bom() -> str:
    return json.dumps(schematic.generate_bom(), indent=2)


def board_summary() -> str:
    return json.dumps(pcb.get_board_summary(), indent=2)


RESOURCES = {
    "kicad://project/info": (project_info, "Active project paths and design rules"),
    "kicad://schematic/components": (schematic_components, "All schematic symbols"),
    "kicad://schematic/bom": (schematic_bom, "Grouped bill of materials"),
    "kicad://pcb/summary": (board_summary, "Board stack-up and statistics"),
}


def register(mcp) -> None:
    for uri, (fn, desc) in RESOURCES.items():
        mcp.resource(uri, name=fn.__name__, description=desc, mime_type="application/json")(fn)
