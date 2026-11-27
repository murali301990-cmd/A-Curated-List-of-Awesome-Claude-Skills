"""Schematic inspection tools (read-only, pure-Python parsing of .kicad_sch)."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from kcaa.context import get_project
from kcaa.utils import sexpr


def _iter_sheet_files(root: Path, _seen: set[Path] | None = None):
    """Yield (path, tree) for the root schematic and every hierarchical sub-sheet."""
    seen = _seen if _seen is not None else set()
    root = root.resolve()
    if root in seen or not root.exists():
        return
    seen.add(root)
    tree = sexpr.parse_file(str(root))
    yield root, tree
    for sheet in sexpr.children(tree, "sheet"):
        props = sexpr.properties(sheet)
        sub = props.get("Sheetfile") or props.get("Sheet file")
        if sub:
            yield from _iter_sheet_files(root.parent / sub, seen)


def parse_components(sch_path: str | Path, include_power: bool = False) -> list[dict]:
    """Return one dict per placed symbol across the whole hierarchy."""
    comps: list[dict] = []
    for path, tree in _iter_sheet_files(Path(sch_path)):
        for sym in sexpr.children(tree, "symbol"):
            lib_id = sexpr.value(sym, "lib_id", "") or ""
            props = sexpr.properties(sym)
            ref = props.get("Reference", "?")
            is_power = lib_id.startswith("power:") or ref.startswith("#")
            if is_power and not include_power:
                continue
            comps.append({
                "reference": ref,
                "value": props.get("Value", ""),
                "footprint": props.get("Footprint", ""),
                "datasheet": props.get("Datasheet", ""),
                "lib_id": lib_id,
                "dnp": sexpr.value(sym, "dnp") == "yes",
                "in_bom": sexpr.value(sym, "in_bom", "yes") != "no",
                "sheet": path.name,
                "fields": {k: v for k, v in props.items()
                           if k not in ("Reference", "Value", "Footprint", "Datasheet")},
            })
    comps.sort(key=lambda c: _ref_sort_key(c["reference"]))
    return comps


def _ref_sort_key(ref: str):
    prefix = "".join(ch for ch in ref if not ch.isdigit())
    digits = "".join(ch for ch in ref if ch.isdigit())
    return (prefix, int(digits) if digits else 0)


def parse_net_labels(sch_path: str | Path) -> dict[str, list[str]]:
    """Map label kind -> sorted unique net names (local, global, hierarchical, power)."""
    out: dict[str, set[str]] = defaultdict(set)
    for _, tree in _iter_sheet_files(Path(sch_path)):
        for kind in ("label", "global_label", "hierarchical_label"):
            for lbl in sexpr.children(tree, kind):
                if len(lbl) > 1 and isinstance(lbl[1], str):
                    out[kind].add(lbl[1])
        for sym in sexpr.children(tree, "symbol"):
            if (sexpr.value(sym, "lib_id", "") or "").startswith("power:"):
                out["power"].add(sexpr.properties(sym).get("Value", ""))
    return {k: sorted(v) for k, v in out.items()}


def build_bom(components: list[dict]) -> list[dict]:
    """Group components by (value, footprint) into BOM lines, skipping DNP / not-in-BOM."""
    groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for c in components:
        if c["dnp"] or not c["in_bom"]:
            continue
        groups[(c["value"], c["footprint"])].append(c["reference"])
    lines = [
        {"value": v, "footprint": fp, "quantity": len(refs),
         "references": sorted(refs, key=_ref_sort_key)}
        for (v, fp), refs in groups.items()
    ]
    lines.sort(key=lambda l: _ref_sort_key(l["references"][0]))
    return lines


# ---- MCP-facing wrappers -------------------------------------------------------------

def list_components(include_power: bool = False) -> list[dict]:
    """List every symbol in the active project's schematic (all sheets)."""
    return parse_components(get_project().require_schematic(), include_power)


def get_component(reference: str) -> dict:
    """Return details for a single symbol, e.g. reference='U3'."""
    for c in list_components(include_power=True):
        if c["reference"].lower() == reference.lower():
            return c
    raise ValueError(f"Component {reference!r} not found in schematic")


def list_net_labels() -> dict[str, list[str]]:
    """List net labels, global labels, hierarchical labels and power nets."""
    return parse_net_labels(get_project().require_schematic())


def generate_bom() -> list[dict]:
    """Grouped bill of materials (value + footprint) from the schematic."""
    return build_bom(list_components())


def register(mcp) -> None:
    for fn in (list_components, get_component, list_net_labels, generate_bom):
        mcp.tool()(fn)
