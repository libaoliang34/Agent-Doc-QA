from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


_ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")


def _interpolate_env(value: Any) -> Any:
    """Interpolate ${ENV_VAR} strings.

    This keeps config files readable and avoids hardcoding secrets.
    """

    if isinstance(value, str):
        def _sub(match: re.Match[str]) -> str:
            key = match.group(1)
            return os.getenv(key, "")

        return _ENV_PATTERN.sub(_sub, value)

    if isinstance(value, dict):
        return {k: _interpolate_env(v) for k, v in value.items()}

    if isinstance(value, list):
        return [_interpolate_env(v) for v in value]

    return value


@dataclass
class AppConfig:
    raw: dict[str, Any]

    @property
    def artifacts_dir(self) -> Path:
        p = self.raw.get("app", {}).get("artifacts_dir", "artifacts")
        return Path(p)


def load_config(config_path: str | Path = "config\\default.yaml") -> AppConfig:
    # Load .env if present for local/dev convenience.
    # This keeps CLI/API/scripts consistent without requiring manual env export.
    load_dotenv(override=False)

    path = Path(config_path)
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    raw = _interpolate_env(raw)
    return AppConfig(raw=raw)
