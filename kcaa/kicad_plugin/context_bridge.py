"""Collect active project paths from the running KiCad (pcbnew) session."""

from __future__ import annotations

from pathlib import Path


def _board():
    try:
        import pcbnew  # type: ignore
    except ImportError:
        return None
    try:
        return pcbnew.GetBoard()
    except Exception:
        return None


def active_board_path() -> str | None:
    board = _board()
    if board is None:
        return None
    name = board.GetFileName()
    return name or None


def active_project() -> dict:
    """Return {'project_dir', 'pcb', 'schematic', 'project_file'} for the open board."""
    pcb = active_board_path()
    if not pcb:
        return {}
    p = Path(pcb)
    info = {"project_dir": str(p.parent), "pcb": str(p)}
    for key, ext in (("schematic", ".kicad_sch"), ("project_file", ".kicad_pro")):
        cand = p.with_suffix(ext)
        if cand.exists():
            info[key] = str(cand)
    return info


def describe_for_prompt() -> str:
    info = active_project()
    if not info:
        return "No board is open in KiCad."
    return "\n".join(f"{k}: {v}" for k, v in info.items())
