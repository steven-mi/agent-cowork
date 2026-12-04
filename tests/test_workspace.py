from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_cowork import store
from agent_cowork.workspace import (
    get_active_workspace,
    normalize_workspace_path,
    set_active_workspace,
    validate_workspace_dir,
)


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "data"
    monkeypatch.setenv("UAD_DATA_DIR", str(root))
    return root


def test_normalize_and_validate(tmp_path: Path) -> None:
    project = tmp_path / "my-app"
    project.mkdir()
    assert normalize_workspace_path(f"{project}/") == str(project.resolve())
    assert validate_workspace_dir(str(project)) == project.resolve()
    with pytest.raises(ValueError, match="does not exist"):
        validate_workspace_dir(str(tmp_path / "missing"))
    file_path = tmp_path / "readme.txt"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="Not a directory"):
        validate_workspace_dir(str(file_path))


def test_active_workspace_persist_and_new_config(data_dir: Path, tmp_path: Path) -> None:
    project = tmp_path / "repo"
    project.mkdir()
    state = store.load_state()
    assert get_active_workspace(state) is None

    path = set_active_workspace(state, str(project))
    assert path == str(project.resolve())
    store.save_state(state)

    reloaded = store.load_state()
    assert get_active_workspace(reloaded) == str(project.resolve())

    updated = store.update_active_workspace(str(project))
    assert get_active_workspace(updated) == str(project.resolve())

    # Clearing
    cleared = store.update_active_workspace(None)
    assert get_active_workspace(cleared) is None

    # Restore and create blank config with active path applied by server helper path
    store.update_active_workspace(str(project))
    active = get_active_workspace(store.load_state())
    config = store.create_blank_configuration(
        "claude-code", workspace_path=active
    )
    assert config["workspacePath"] == str(project.resolve())

    # state.json shape
    raw = json.loads((data_dir / "state.json").read_text(encoding="utf-8"))
    assert raw["meta"]["activeWorkspacePath"] == str(project.resolve())
