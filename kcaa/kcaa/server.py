"""Server setup and tool registration.

Supports both MCP SDK generations: ``mcp>=2`` (``MCPServer``) and ``mcp 1.x`` (``FastMCP``).
"""

from __future__ import annotations

import argparse
import functools
import logging

from kcaa import __version__, context, prompts, resources, tools

log = logging.getLogger("kcaa")

INSTRUCTIONS = (
    "kcaa exposes a KiCad project to AI assistants. Call get_project_info first; if no "
    "project is active, call set_project with the .kicad_pro path. Inspection tools are "
    "read-only. Export tools write only into <project>/kcaa_out. ERC/DRC/export tools need "
    "kicad-cli (KiCad 7+)."
)


def _server_class():
    try:
        from mcp.server.mcpserver import MCPServer  # mcp >= 2
        return MCPServer
    except ImportError:
        from mcp.server.fastmcp import FastMCP  # mcp 1.x
        return FastMCP


def _tool_error_class():
    try:
        from mcp.server.mcpserver.exceptions import ToolError
    except ImportError:
        from mcp.server.fastmcp.exceptions import ToolError
    return ToolError


# Failures the model should see verbatim so it can recover (e.g. call set_project).
EXPECTED_ERRORS = (ValueError, OSError, PermissionError, RuntimeError, LookupError)


class _ToolRegistrar:
    """Proxy around the MCP server whose ``tool()`` re-raises expected exceptions as
    ``ToolError``. mcp>=2 hides the text of any other exception from the client."""

    def __init__(self, mcp):
        self._mcp = mcp
        self._tool_error = _tool_error_class()

    def tool(self, *args, **kwargs):
        register = self._mcp.tool(*args, **kwargs)
        tool_error = self._tool_error

        def decorator(fn):
            @functools.wraps(fn)  # keeps the signature, so the input schema is unchanged
            def wrapper(*a, **kw):
                try:
                    return fn(*a, **kw)
                except EXPECTED_ERRORS as exc:
                    raise tool_error(f"{type(exc).__name__}: {exc}") from exc
            register(wrapper)
            return fn
        return decorator


def create_server():
    cls = _server_class()
    mcp = cls("kcaa", instructions=INSTRUCTIONS)
    tools.register_all(_ToolRegistrar(mcp))
    resources.register(mcp)
    prompts.register(mcp)
    return mcp


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="kcaa", description="KiCad AI Assistant MCP server")
    parser.add_argument("--project", help="Path to a .kicad_pro file or project folder")
    parser.add_argument("--transport", default="stdio", choices=["stdio", "sse", "streamable-http"])
    parser.add_argument("--version", action="version", version=f"kcaa {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    # stdout carries the JSON-RPC stream on stdio; logs must go to stderr.
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if args.project:
        context.set_project(args.project)
    create_server().run(transport=args.transport)


if __name__ == "__main__":
    main()
