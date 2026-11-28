"""MCP tool implementations. Each module exposes plain functions plus ``register(mcp)``."""

from kcaa.tools import calc, export, pcb, project, schematic

MODULES = (project, schematic, pcb, export, calc)


def register_all(mcp) -> None:
    for module in MODULES:
        module.register(mcp)
