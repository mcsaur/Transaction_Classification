"""The script that starts the program with settings of its own, for invented files."""

import importlib.util
from pathlib import Path
from types import ModuleType

import platformdirs
import pytest

from transaction_classification import main
from transaction_classification.adapters.private_folder import create_private_folder
from transaction_classification.adapters.running_program import only_one_program

SCRIPT = Path(__file__).parents[2] / "scripts" / "try_program.py"


@pytest.fixture
def started() -> list[Path]:
    """The folders that the program was started with."""
    return []


@pytest.fixture
def script(tmp_path: Path, started: list[Path], monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The script with a folder of this test. It only writes down that it would start."""
    spec = importlib.util.spec_from_file_location("try_program", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def run(_page: Path, own_folder: Path, _open_browser: object) -> int:
        started.append(own_folder)
        return 0

    monkeypatch.setattr(module, "run", run)
    monkeypatch.setattr(module, "TRIAL_FOLDER", tmp_path / "trial")
    return module


@pytest.fixture
def saved(tmp_path: Path) -> Path:
    """A file from an earlier trial."""
    create_private_folder(tmp_path / "trial")
    (tmp_path / "trial" / "settings.db").touch()
    return tmp_path / "trial" / "settings.db"


def test_the_trial_never_uses_the_real_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    used: list[Path] = []

    def run(_page: Path, own_folder: Path, _open_browser: object) -> int:
        used.append(own_folder)
        return 0

    monkeypatch.setattr(main, "run", run)
    main.main()
    spec = importlib.util.spec_from_file_location("try_program", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main([])
    real, trial = used
    assert real == platformdirs.user_data_path("TransactionClassification", appauthor=False)
    assert trial != real
    assert real not in trial.parents
    assert trial not in real.parents


def test_the_trial_goes_on_with_its_settings(
    script: ModuleType, saved: Path, started: list[Path]
) -> None:
    assert script.main([]) == 0
    assert saved.exists()
    assert started == [saved.parent]


def test_a_new_trial_begins_empty(script: ModuleType, saved: Path, started: list[Path]) -> None:
    assert script.main(["--new"]) == 0
    assert not saved.exists()
    # Also if there was none before.
    assert script.main(["--new"]) == 0
    assert started == [saved.parent] * 2


def test_a_running_trial_is_not_deleted(
    script: ModuleType, saved: Path, started: list[Path], capsys: pytest.CaptureFixture[str]
) -> None:
    with only_one_program(saved.parent):
        assert script.main(["--new"]) == 1
    assert saved.exists()
    assert started == []
    assert "still running" in capsys.readouterr().out


def test_an_unknown_word_starts_and_deletes_nothing(
    script: ModuleType, saved: Path, started: list[Path]
) -> None:
    assert script.main(["--now"]) == 2
    assert saved.exists()
    assert started == []
