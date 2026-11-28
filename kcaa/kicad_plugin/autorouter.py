"""FreeRouting integration: export Specctra DSN, run FreeRouting headless, import the SES.

Requires Java 17+ and the FreeRouting jar (https://github.com/freerouting/freerouting).
Must run inside KiCad's pcbnew Python (it uses the live board object).
"""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


class AutorouteError(RuntimeError):
    pass


@dataclass
class AutorouteResult:
    dsn: str
    ses: str
    returncode: int
    log: str

    def as_text(self) -> str:
        status = "succeeded" if self.returncode == 0 else f"failed (exit {self.returncode})"
        return f"FreeRouting {status}.\nDSN: {self.dsn}\nSES: {self.ses}\n{self.log[-3000:]}"


def build_command(java: str, jar: str, dsn: str, ses: str, passes: int = 20,
                  threads: int = 0) -> list[str]:
    cmd = [java, "-jar", jar, "-de", dsn, "-do", ses, "-mp", str(passes)]
    if threads > 0:
        cmd += ["-mt", str(threads)]
    return cmd


def _export_dsn(pcbnew, board, path: str) -> bool:
    try:
        return pcbnew.ExportSpecctraDSN(board, path)   # KiCad 7+
    except TypeError:
        return pcbnew.ExportSpecctraDSN(path)          # KiCad 6


def _import_ses(pcbnew, board, path: str) -> bool:
    try:
        return pcbnew.ImportSpecctraSES(board, path)
    except TypeError:
        return pcbnew.ImportSpecctraSES(path)


def autoroute(jar: str, java: str = "java", passes: int = 20, timeout: float = 1800,
              work_dir: str | None = None) -> AutorouteResult:
    try:
        import pcbnew  # type: ignore
    except ImportError as exc:
        raise AutorouteError("autoroute must run inside KiCad (pcbnew not importable)") from exc
    if not jar or not Path(jar).exists():
        raise AutorouteError(f"FreeRouting jar not found: {jar!r} (set it in Settings)")

    board = pcbnew.GetBoard()
    base = Path(board.GetFileName() or "board").stem
    out_dir = Path(work_dir or tempfile.mkdtemp(prefix="kcaa_route_"))
    dsn, ses = str(out_dir / f"{base}.dsn"), str(out_dir / f"{base}.ses")

    if not _export_dsn(pcbnew, board, dsn):
        raise AutorouteError("Specctra DSN export failed")
    proc = subprocess.run(build_command(java, jar, dsn, ses, passes),
                          capture_output=True, text=True, timeout=timeout)
    log = proc.stdout + proc.stderr
    if proc.returncode == 0 and Path(ses).exists():
        if not _import_ses(pcbnew, board, ses):
            raise AutorouteError("SES import failed\n" + log[-2000:])
        pcbnew.Refresh()
    return AutorouteResult(dsn, ses, proc.returncode, log)
