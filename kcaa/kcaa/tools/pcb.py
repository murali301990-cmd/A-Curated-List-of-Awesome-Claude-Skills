"""PCB inspection tools (read-only, pure-Python parsing of .kicad_pcb)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from kcaa.context import get_project
from kcaa.utils import sexpr


def _xy(node, name: str) -> tuple[float, float] | None:
    c = sexpr.child(node, name)
    if c and len(c) >= 3:
        try:
            return float(c[1]), float(c[2])
        except ValueError:
            return None
    return None


def _board_outline_bbox(tree) -> dict | None:
    xs: list[float] = []
    ys: list[float] = []
    for kind in ("gr_line", "gr_rect", "gr_arc", "gr_circle", "gr_poly"):
        for g in sexpr.children(tree, kind):
            if sexpr.value(g, "layer") != "Edge.Cuts":
                continue
            for key in ("start", "end", "mid", "center"):
                pt = _xy(g, key)
                if pt:
                    xs.append(pt[0])
                    ys.append(pt[1])
            pts = sexpr.child(g, "pts")
            for xy in sexpr.children(pts, "xy") if pts else []:
                xs.append(float(xy[1]))
                ys.append(float(xy[2]))
    if not xs:
        return None
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    return {"min_x": min(xs), "min_y": min(ys), "width_mm": round(w, 3), "height_mm": round(h, 3)}


def parse_board(pcb_path: str | Path) -> dict:
    tree = sexpr.parse_file(str(pcb_path))
    layers_node = sexpr.child(tree, "layers")
    copper = []
    if layers_node:
        for entry in layers_node[1:]:
            if isinstance(entry, list) and len(entry) >= 3 and entry[2] in ("signal", "power", "mixed", "jumper"):
                copper.append(entry[1])

    nets = [n[2] for n in sexpr.children(tree, "net") if len(n) >= 3 and n[2]]
    footprints = []
    for fp in sexpr.children(tree, "footprint"):
        ref = ""
        val = ""
        props = sexpr.properties(fp)
        ref = props.get("Reference", "")
        val = props.get("Value", "")
        # KiCad 6/7 store reference/value as fp_text instead of property.
        for t in sexpr.children(fp, "fp_text"):
            if len(t) >= 3 and t[1] == "reference" and not ref:
                ref = t[2]
            if len(t) >= 3 and t[1] == "value" and not val:
                val = t[2]
        at = _xy(fp, "at")
        footprints.append({
            "reference": ref, "value": val, "footprint": fp[1] if len(fp) > 1 and isinstance(fp[1], str) else "",
            "layer": sexpr.value(fp, "layer", ""), "x_mm": at[0] if at else None, "y_mm": at[1] if at else None,
        })

    segs = sexpr.children(tree, "segment") + sexpr.children(tree, "arc")
    widths = Counter()
    length = 0.0
    for s in segs:
        w = sexpr.value(s, "width")
        if w:
            widths[float(w)] += 1
        a, b = _xy(s, "start"), _xy(s, "end")
        if a and b:
            length += ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5

    general = sexpr.child(tree, "general")
    thickness = sexpr.value(general, "thickness") if general else None

    return {
        "file": str(pcb_path),
        "copper_layers": copper,
        "copper_layer_count": len(copper),
        "board_thickness_mm": float(thickness) if thickness else None,
        "outline": _board_outline_bbox(tree),
        "footprint_count": len(footprints),
        "net_count": len(nets),
        "track_segment_count": len(segs),
        "track_length_mm": round(length, 2),
        "track_widths_mm": dict(sorted(widths.items())),
        "via_count": len(sexpr.children(tree, "via")),
        "zone_count": len(sexpr.children(tree, "zone")),
        "nets": nets,
        "footprints": footprints,
    }


# ---- MCP-facing wrappers -------------------------------------------------------------

def get_board_summary() -> dict:
    """Layer stack, outline size, footprint / net / track / via / zone counts for the board."""
    info = parse_board(get_project().require_pcb())
    info.pop("footprints")
    info["nets"] = info["nets"][:200]
    return info


def list_footprints(layer: str = "") -> list[dict]:
    """List placed footprints with position; optionally filter by layer (e.g. 'B.Cu')."""
    fps = parse_board(get_project().require_pcb())["footprints"]
    return [f for f in fps if not layer or f["layer"] == layer]


def register(mcp) -> None:
    for fn in (get_board_summary, list_footprints):
        mcp.tool()(fn)
