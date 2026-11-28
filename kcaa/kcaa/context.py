"""Active-project context shared by all tools.

The server is single-user (one KiCad session), so a module-level context is enough.
The KiCad plugin sets it at start-up via ``KCAA_PROJECT_DIR`` or by calling the
``set_project`` tool; tools then resolve schematic / PCB paths from it.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, asdict
from pathlib import Path

from kcaa.config import get_config


class NoProjectError(RuntimeError):
    pass


@dataclass
class ProjectContext:
    project_dir: Path
    name: str
    project_file: Path | None
    schematic: Path | None
    pcb: Path | None

    @classmethod
    def from_path(cls, path: str | Path) -> "ProjectContext":
        p = Path(path).expanduser().resolve()
        if p.is_file():
            directory, stem = p.parent, p.stem
        elif p.is_dir():
            directory = p
            pros = sorted(directory.glob("*.kicad_pro"))
            stem = pros[0].stem if pros else directory.name
        else:
            raise FileNotFoundError(f"Project path does not exist: {p}")

        def pick(ext: str) -> Path | None:
            preferred = directory / f"{stem}{ext}"
            if preferred.exists():
                return preferred
            others = sorted(directory.glob(f"*{ext}"))
            return others[0] if others else None

        return cls(directory, stem, pick(".kicad_pro"), pick(".kicad_sch"), pick(".kicad_pcb"))

    @property
    def output_dir(self) -> Path:
        out = self.project_dir / get_config().output_dir_name
        out.mkdir(parents=True, exist_ok=True)
        return out

    def require_schematic(self) -> Path:
        if not self.schematic:
            raise NoProjectError(f"No .kicad_sch found in {self.project_dir}")
        return self.schematic

    def require_pcb(self) -> Path:
        if not self.pcb:
            raise NoProjectError(f"No .kicad_pcb found in {self.project_dir}")
        return self.pcb

    def as_dict(self) -> dict:
        return {k: (str(v) if isinstance(v, Path) else v) for k, v in asdict(self).items()}


_lock = threading.Lock()
_current: ProjectContext | None = None


def set_project(path: str | Path) -> ProjectContext:
    global _current
    ctx = ProjectContext.from_path(path)
    with _lock:
        _current = ctx
    return ctx


def get_project() -> ProjectContext:
    global _current
    with _lock:
        if _current is None:
            env_dir = get_config().project_dir
            if env_dir:
                _current = ProjectContext.from_path(env_dir)
        if _current is None:
            raise NoProjectError(
                "No KiCad project is active. Call set_project(path) or set KCAA_PROJECT_DIR."
            )
        return _current


def clear_project() -> None:
    global _current
    with _lock:
        _current = None
