"""Tests for storage.file_store helpers."""

import re
import sys
from pathlib import Path

import pytest


def test_get_session_dir_creates_directory(tmp_path):
    from storage.file_store import get_session_dir

    session_dir = get_session_dir(str(tmp_path))
    assert Path(session_dir).exists()
    assert Path(session_dir).is_dir()


def test_get_session_dir_name_format(tmp_path):
    from storage.file_store import get_session_dir

    session_dir = get_session_dir(str(tmp_path))
    dir_name = Path(session_dir).name
    # Should match YYYY-MM-DD_HH-mm
    assert re.match(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}$", dir_name), (
        f"Directory name '{dir_name}' does not match YYYY-MM-DD_HH-mm format"
    )


def test_get_session_dir_with_alias(tmp_path):
    from storage.file_store import get_session_dir

    session_dir = get_session_dir(str(tmp_path), alias="my-stream")
    dir_name = Path(session_dir).name
    # Should match YYYY-MM-DD_HH-mm_alias
    assert re.match(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}_my-stream$", dir_name), (
        f"Directory name '{dir_name}' does not match YYYY-MM-DD_HH-mm_alias format"
    )


def test_get_session_dir_without_alias_no_trailing_underscore(tmp_path):
    from storage.file_store import get_session_dir

    session_dir = get_session_dir(str(tmp_path))
    dir_name = Path(session_dir).name
    assert not dir_name.endswith("_"), (
        f"Directory name '{dir_name}' should not end with '_' when alias is empty"
    )


def test_get_session_dir_returns_path_under_base_dir(tmp_path):
    from storage.file_store import get_session_dir

    session_dir = get_session_dir(str(tmp_path))
    assert Path(session_dir).parent == tmp_path


def test_get_default_base_dir_returns_string():
    from storage.file_store import get_default_base_dir

    base_dir = get_default_base_dir()
    assert isinstance(base_dir, str)
    assert len(base_dir) > 0


def test_get_default_base_dir_contains_app_name():
    from storage.file_store import get_default_base_dir

    base_dir = get_default_base_dir()
    assert "LivestreamRecorder" in base_dir


def test_get_default_base_dir_macos_path():
    """On macOS the base dir should be under ~/Library/Application Support."""
    if sys.platform != "darwin":
        pytest.skip("macOS-only test")

    from storage.file_store import get_default_base_dir

    base_dir = get_default_base_dir()
    assert "Library/Application Support" in base_dir
