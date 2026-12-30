from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from rizzscript import config
from rizzscript.config import DEFAULT_NAMING_MODEL, Settings, load_settings, save_settings


def test_round_trip_creates_the_folder(tmp_path: Path) -> None:
    path = tmp_path / "new" / "config.json"
    settings = Settings("a", "b", "some-model")
    save_settings(settings, path)
    assert load_settings(path) == settings
    assert [p.name for p in path.parent.iterdir()] == ["config.json"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_only_the_owner_can_read_the_keys(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{}")
    path.chmod(0o644)
    save_settings(Settings("a"), path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"assemblyai_api_key": 5}'])
def test_a_damaged_file_gives_defaults(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.json"
    path.write_text(content)
    assert load_settings(path) == Settings()


def test_reads_the_old_file_until_a_new_one_exists(tmp_path: Path) -> None:
    old, new = tmp_path / "old.json", tmp_path / "new.json"
    old.write_text(json.dumps({"api_key": "v1-key"}))
    assert load_settings(new, old) == Settings("v1-key", "", DEFAULT_NAMING_MODEL)
    save_settings(Settings("v3-key"), new)
    assert load_settings(new, old).assemblyai_api_key == "v3-key"


def test_environment_overrides_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings("file-a", "file-o")
    assert config.effective_assemblyai_key(settings) == "file-a"
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "env-a")
    monkeypatch.setenv("OPENAI_API_KEY", " env-o ")
    assert config.effective_assemblyai_key(settings) == "env-a"
    assert config.effective_openai_key(settings) == "env-o"


def test_a_failed_save_keeps_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "config.json"
    save_settings(Settings("keep"), path)

    def fail(*_args: object, **_kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(config.json, "dump", fail)
    with pytest.raises(OSError, match="disk full"):
        save_settings(Settings("lost"), path)
    monkeypatch.undo()
    assert load_settings(path).assemblyai_api_key == "keep"
    assert len(list(tmp_path.iterdir())) == 1
