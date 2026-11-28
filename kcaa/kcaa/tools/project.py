"""Project-level tools: select the active project and inspect its files."""

from __future__ import annotations

import json

from kcaa import context
from kcaa.config import get_config
from kcaa.utils.kicad_cli import cli_version_string

KICAD_EXTS = (".kicad_pro", ".kicad_sch", ".kicad_pcb", ".kicad_sym", ".kicad_mod",
              ".kicad_dru", ".kicad_wks", ".net", ".csv", ".gbr", ".drl", ".pdf")


def set_project(path: str) -> dict:
    """Make a KiCad project the active one. `path` may be a .kicad_pro file or its folder."""
    return context.set_project(path).as_dict()


def get_project_info() -> dict:
    """Active project paths, kicad-cli location and key settings from the .kicad_pro."""
    ctx = context.get_project()
    info = ctx.as_dict()
    info["kicad_cli"] = get_config().kicad_cli
    info["kicad_cli_version"] = cli_version_string() or None
    if ctx.project_file and ctx.project_file.exists():
        try:
            pro = json.loads(ctx.project_file.read_text(encoding="utf-8"))
            rules = pro.get("board", {}).get("design_settings", {}).get("rules", {})
            info["design_rules"] = {k: rules[k] for k in sorted(rules)
                                    if k.startswith(("min_", "max_"))}
            info["net_classes"] = [
                {k: nc.get(k) for k in ("name", "clearance", "track_width", "via_diameter", "via_drill")}
                for nc in pro.get("net_settings", {}).get("classes", [])
            ]
        except (json.JSONDecodeError, OSError) as exc:
            info["project_file_error"] = str(exc)
    return info


def list_project_files() -> list[dict]:
    """List KiCad-related files in the project folder (and the kcaa output folder)."""
    ctx = context.get_project()
    files = []
    for p in sorted(ctx.project_dir.rglob("*")):
        if p.is_file() and p.suffix in KICAD_EXTS and "-backups" not in p.parts[-2]:
            files.append({"path": str(p.relative_to(ctx.project_dir)), "bytes": p.stat().st_size})
    return files


def register(mcp) -> None:
    for fn in (set_project, get_project_info, list_project_files):
        mcp.tool()(fn)
