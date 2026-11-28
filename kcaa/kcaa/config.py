"""Configuration and KiCad installation detection.

Resolution order for ``kicad-cli``:
  1. ``KICAD_CLI`` environment variable
  2. ``kicad-cli`` on ``PATH``
  3. Well-known install locations for Windows / macOS / Linux
"""

from __future__ import annotations

import glob
import os
import platform
import shutil
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path


def _candidate_cli_paths() -> list[str]:
    system = platform.system()
    if system == "Windows":
        roots = [os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]
        found: list[str] = []
        for root in roots:
            # Newest version first: C:\Program Files\KiCad\9.0\bin\kicad-cli.exe
            found += sorted(glob.glob(os.path.join(root, "KiCad", "*", "bin", "kicad-cli.exe")),
                            reverse=True)
        return found
    if system == "Darwin":
        return ["/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"]
    return ["/usr/bin/kicad-cli", "/usr/local/bin/kicad-cli",
            "/var/lib/flatpak/exports/bin/org.kicad.KiCad"]


def find_kicad_cli() -> str | None:
    env = os.environ.get("KICAD_CLI")
    if env and Path(env).exists():
        return env
    on_path = shutil.which("kicad-cli")
    if on_path:
        return on_path
    for cand in _candidate_cli_paths():
        if Path(cand).exists():
            return cand
    return None


def kicad_user_plugin_dir(version: str = "9.0") -> Path:
    """Directory where KiCad looks for user action plugins (scripting/plugins)."""
    system = platform.system()
    home = Path.home()
    if system == "Windows":
        return home / "Documents" / "KiCad" / version / "scripting" / "plugins"
    if system == "Darwin":
        return home / "Documents" / "KiCad" / version / "scripting" / "plugins"
    return home / ".local" / "share" / "kicad" / version / "scripting" / "plugins"


@dataclass
class Config:
    kicad_cli: str | None = None
    project_dir: str | None = None
    output_dir_name: str = "kcaa_out"
    allow_writes: bool = True
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            kicad_cli=find_kicad_cli(),
            project_dir=os.environ.get("KCAA_PROJECT_DIR") or None,
            output_dir_name=os.environ.get("KCAA_OUTPUT_DIR", "kcaa_out"),
            allow_writes=os.environ.get("KCAA_READ_ONLY", "").lower() not in ("1", "true", "yes"),
        )


@lru_cache(maxsize=1)
def get_config() -> Config:
    return Config.from_env()


def reset_config() -> None:
    """Clear the cached config (used by tests after changing env vars)."""
    get_config.cache_clear()
