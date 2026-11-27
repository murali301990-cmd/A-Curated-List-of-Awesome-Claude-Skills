"""Thin wrapper around the ``kicad-cli`` executable (KiCad 7+)."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from typing import Sequence

from kcaa.config import get_config


class KiCadCliNotFound(RuntimeError):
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
        return {
            "command": " ".join(self.command),
            "returncode": self.returncode,
            "ok": self.ok,
            "stdout": self.stdout[-4000:],
            "stderr": self.stderr[-4000:],
        }


def run_kicad_cli(args: Sequence[str], timeout: float = 300.0) -> CliResult:
    """Run ``kicad-cli <args>`` and capture its output."""
    cli = get_config().kicad_cli
    if not cli:
        raise KiCadCliNotFound(
            "kicad-cli was not found. Install KiCad 7+ or set KICAD_CLI to its full path."
        )
    cmd = [cli, *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return CliResult(cmd, proc.returncode, proc.stdout, proc.stderr)
