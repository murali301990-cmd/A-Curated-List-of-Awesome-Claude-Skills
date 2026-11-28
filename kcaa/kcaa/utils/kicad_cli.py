"""Thin wrapper around the ``kicad-cli`` executable (KiCad 7+)."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from typing import Sequence

from kcaa.config import get_config


class KiCadCliNotFound(RuntimeError):
    pass


class KiCadVersionError(RuntimeError):
    pass


@dataclass
class CliResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def as_dict(self) -> dict:
        d = {
            "command": " ".join(self.command),
            "returncode": self.returncode,
            "ok": self.ok,
            "stdout": self.stdout[-4000:],
            "stderr": self.stderr[-4000:],
        }
        if not self.ok and "Failed to load" in self.stdout + self.stderr:
            d["hint"] = (
                f"kicad-cli {cli_version_string() or '?'} could not open the file. The usual cause "
                "is a file saved by a newer KiCad than this kicad-cli; install the same KiCad "
                "version that saved the project, or point KICAD_CLI at it."
            )
        return d


def _cli() -> str:
    cli = get_config().kicad_cli
    if not cli:
        raise KiCadCliNotFound(
            "kicad-cli was not found. Install KiCad 7+ or set KICAD_CLI to its full path."
        )
    return cli


@lru_cache(maxsize=8)
def _version_for(cli: str) -> str:
    try:
        out = subprocess.run([cli, "version"], capture_output=True, text=True, timeout=30)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def cli_version_string() -> str:
    cli = get_config().kicad_cli
    return _version_for(cli) if cli else ""


def cli_version() -> tuple[int, int]:
    """(major, minor) of the configured kicad-cli, or (0, 0) if unknown."""
    m = re.match(r"(\d+)\.(\d+)", cli_version_string())
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def require_version(major: int, feature: str) -> None:
    """Raise a clear error when ``feature`` needs a newer kicad-cli than the one found."""
    _cli()
    have = cli_version()
    if have != (0, 0) and have[0] < major:
        raise KiCadVersionError(
            f"{feature} needs kicad-cli from KiCad {major}.0 or newer; found {cli_version_string()} "
            f"at {get_config().kicad_cli}. Install a newer KiCad or set KICAD_CLI."
        )


def run_kicad_cli(args: Sequence[str], timeout: float = 300.0) -> CliResult:
    """Run ``kicad-cli <args>`` and capture its output."""
    cmd = [_cli(), *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return CliResult(cmd, proc.returncode, proc.stdout, proc.stderr)
