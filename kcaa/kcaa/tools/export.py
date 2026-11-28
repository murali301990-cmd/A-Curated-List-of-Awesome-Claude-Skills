"""Checks and fabrication exports via kicad-cli (ERC, DRC, Gerbers, drill, BOM, netlist, PDF)."""

from __future__ import annotations

import json
from pathlib import Path

from kcaa.config import get_config
from kcaa.context import get_project
from kcaa.utils.kicad_cli import require_version, run_kicad_cli


def _summarise_report(report_path: Path) -> dict:
    """Summarise a kicad-cli JSON ERC/DRC report by severity and type."""
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    items = list(data.get("violations", []))
    for sheet in data.get("sheets", []):  # ERC groups by sheet
        items += sheet.get("violations", [])
    items += data.get("unconnected_items", [])
    by_sev: dict[str, int] = {}
    by_type: dict[str, int] = {}
    for v in items:
        by_sev[v.get("severity", "?")] = by_sev.get(v.get("severity", "?"), 0) + 1
        by_type[v.get("type", "?")] = by_type.get(v.get("type", "?"), 0) + 1
    return {
        "total": len(items),
        "by_severity": by_sev,
        "by_type": dict(sorted(by_type.items(), key=lambda kv: -kv[1])),
        "first_items": [{"type": v.get("type"), "severity": v.get("severity"),
                         "description": v.get("description"),
                         "items": [i.get("description") for i in v.get("items", [])][:3]}
                        for v in items[:25]],
    }


def run_erc() -> dict:
    """Run the electrical rules check on the schematic and summarise violations."""
    require_version(8, "ERC")
    ctx = get_project()
    out = ctx.output_dir / f"{ctx.name}-erc.json"
    res = run_kicad_cli(["sch", "erc", "--format", "json", "--severity-all",
                         "-o", str(out), str(ctx.require_schematic())])
    return {**res.as_dict(), "report": str(out), "summary": _summarise_report(out)}


def run_drc(schematic_parity: bool = True) -> dict:
    """Run the design rules check on the board (optionally with schematic parity)."""
    require_version(8, "DRC")
    ctx = get_project()
    out = ctx.output_dir / f"{ctx.name}-drc.json"
    args = ["pcb", "drc", "--format", "json", "--severity-all", "-o", str(out)]
    if schematic_parity:
        args.append("--schematic-parity")
    res = run_kicad_cli([*args, str(ctx.require_pcb())])
    return {**res.as_dict(), "report": str(out), "summary": _summarise_report(out)}


def _require_writes() -> None:
    if not get_config().allow_writes:
        raise PermissionError("kcaa is in read-only mode (KCAA_READ_ONLY=1)")


def export_gerbers(layers: str = "") -> dict:
    """Export Gerbers (and drill files) to <project>/kcaa_out/gerbers. `layers` e.g. 'F.Cu,B.Cu'."""
    _require_writes()
    ctx = get_project()
    out = ctx.output_dir / "gerbers"
    out.mkdir(exist_ok=True)
    args = ["pcb", "export", "gerbers", "-o", str(out) + "/"]
    if layers:
        args += ["--layers", layers]
    g = run_kicad_cli([*args, str(ctx.require_pcb())])
    d = run_kicad_cli(["pcb", "export", "drill", "-o", str(out) + "/", str(ctx.require_pcb())])
    return {"gerbers": g.as_dict(), "drill": d.as_dict(), "output_dir": str(out),
            "files": sorted(p.name for p in out.iterdir())}


def export_bom_csv(grouped: bool = True, exclude_dnp: bool = True) -> dict:
    """Export a CSV bill of materials from the schematic via kicad-cli (KiCad 8+).
    On older KiCad, generate_bom gives the same grouping without kicad-cli."""
    _require_writes()
    require_version(8, "CSV BOM export")
    ctx = get_project()
    out = ctx.output_dir / f"{ctx.name}-bom.csv"
    args = ["sch", "export", "bom", "-o", str(out)]
    if grouped:  # one line per value + footprint, like generate_bom
        args += ["--group-by", "Value,Footprint"]
    if exclude_dnp:
        args.append("--exclude-dnp")
    res = run_kicad_cli([*args, str(ctx.require_schematic())])
    return {**res.as_dict(), "file": str(out)}


def export_netlist() -> dict:
    """Export a KiCad netlist from the schematic."""
    _require_writes()
    ctx = get_project()
    out = ctx.output_dir / f"{ctx.name}.net"
    res = run_kicad_cli(["sch", "export", "netlist", "-o", str(out), str(ctx.require_schematic())])
    return {**res.as_dict(), "file": str(out)}


def export_schematic_pdf() -> dict:
    """Plot the schematic to PDF."""
    _require_writes()
    ctx = get_project()
    out = ctx.output_dir / f"{ctx.name}-schematic.pdf"
    res = run_kicad_cli(["sch", "export", "pdf", "-o", str(out), str(ctx.require_schematic())])
    return {**res.as_dict(), "file": str(out)}


def register(mcp) -> None:
    for fn in (run_erc, run_drc, export_gerbers, export_bom_csv, export_netlist, export_schematic_pdf):
        mcp.tool()(fn)
