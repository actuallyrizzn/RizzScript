"""Load and save settings.

Settings are plain JSON in the per-user config directory, readable only by the
owner on systems with POSIX permissions. The keys are not encrypted.
``ASSEMBLYAI_API_KEY`` and ``OPENAI_API_KEY`` take precedence over the file.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from platformdirs import user_config_path

DEFAULT_NAMING_MODEL = "gpt-6.2-sol"

ASSEMBLYAI_ENV = "ASSEMBLYAI_API_KEY"
OPENAI_ENV = "OPENAI_API_KEY"


@dataclass(frozen=True)
class Settings:
    """What the user has saved. Use the ``effective_*`` functions to read keys."""

    assemblyai_api_key: str = ""
    openai_api_key: str = ""
    naming_model: str = DEFAULT_NAMING_MODEL


def effective_assemblyai_key(settings: Settings) -> str:
    return os.environ.get(ASSEMBLYAI_ENV, "").strip() or settings.assemblyai_api_key


def effective_openai_key(settings: Settings) -> str:
    return os.environ.get(OPENAI_ENV, "").strip() or settings.openai_api_key


def default_config_path() -> Path:
    return user_config_path("RizzScript", appauthor=False) / "config.json"


def load_settings(path: Path, legacy_path: Path | None = None) -> Settings:
    """Read settings from ``path``.

    If it does not exist yet, fall back to ``legacy_path``: the ``config.json``
    that versions 1 and 2 kept in the working directory. A missing or unreadable
    file gives the defaults, so a damaged config never stops the app starting.
    """
    for candidate in (path, legacy_path):
        if candidate is not None and candidate.is_file():
            return _parse(candidate)
    return Settings()


def save_settings(settings: Settings, path: Path) -> None:
    """Write atomically, so an interrupted save cannot lose the existing keys."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # mkstemp creates the file with mode 0600, and replace() keeps that mode.
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".tmp")
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(asdict(settings), handle, indent=2)
        temp.replace(path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _parse(path: Path) -> Settings:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    # Version 1 stored its only key as "api_key".
    return Settings(
        assemblyai_api_key=_text(data, "assemblyai_api_key") or _text(data, "api_key"),
        openai_api_key=_text(data, "openai_api_key"),
        naming_model=_text(data, "naming_model") or DEFAULT_NAMING_MODEL,
    )


def _text(data: Mapping[str, Any], key: str) -> str:
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""
