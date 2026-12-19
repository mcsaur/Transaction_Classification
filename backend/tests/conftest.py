"""Shared by several test files."""

from pathlib import Path

import pytest

from transaction_classification.adapters.settings_file import UserSettings, open_settings


@pytest.fixture
def local_settings(tmp_path_factory: pytest.TempPathFactory) -> UserSettings:
    """New settings of the local user, in a folder that no other part of the test uses."""
    folder: Path = tmp_path_factory.mktemp("settings")
    opened = open_settings(folder)
    return opened.for_user(opened.local_user_id)
