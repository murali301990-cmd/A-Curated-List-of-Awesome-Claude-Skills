"""Load/save plugin settings (JSON in the user's config directory).

API keys are read from the environment (ANTHROPIC_API_KEY / OPENAI_API_KEY) when the
settings file does not hold one; storing a key in the file is optional.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "openai": "gpt-4o"}


def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "kcaa"


def settings_path() -> Path:
    return Path(os.environ.get("KCAA_SETTINGS", config_dir() / "settings.json"))


@dataclass
class Settings:
    provider: str = "anthropic"          # "anthropic" | "openai"
    model: str = DEFAULT_MODELS["anthropic"]
    api_key: str = ""                    # empty -> use environment variable
    base_url: str = ""                   # optional proxy / compatible endpoint
    effort: str = "high"                 # Anthropic output_config.effort
    max_tokens: int = 16000
    max_iterations: int = 25             # tool-call round trips per user message
    python_path: str = ""                # interpreter with kcaa installed; empty -> sys.executable
    confirm_writes: bool = True
    freerouting_jar: str = ""
    java_path: str = "java"

    def resolved_api_key(self) -> str:
        if self.api_key:
            return self.api_key
        env = "ANTHROPIC_API_KEY" if self.provider == "anthropic" else "OPENAI_API_KEY"
        return os.environ.get(env, "")

    def validate(self) -> list[str]:
        problems = []
        if self.provider not in DEFAULT_MODELS:
            problems.append(f"Unknown provider {self.provider!r}")
        if not self.model:
            problems.append("Model is empty")
        if self.max_iterations < 1:
            problems.append("max_iterations must be >= 1")
        return problems


def load(path: Path | None = None) -> Settings:
    path = path or settings_path()
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Settings()
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in data.items() if k in known})


def save(settings: Settings, path: Path | None = None) -> Path:
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    if settings.api_key and sys.platform != "win32":
        os.chmod(path, 0o600)
    return path
