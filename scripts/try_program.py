"""Starts the program with settings of its own, so invented accounts never get into the real ones.

uv run --project backend scripts/try_program.py          go on with the trial
uv run --project backend scripts/try_program.py --new    delete the trial's settings and begin again
"""

import shutil
import sys
import webbrowser
from pathlib import Path

import platformdirs

from transaction_classification.adapters.running_program import only_one_program
from transaction_classification.main import PAGE_FOLDER, run

# Beside the folder of the real settings, but never the same one.
TRIAL_FOLDER = platformdirs.user_data_path("TransactionClassificationTrial", appauthor=False)


def forget(folder: Path) -> bool:
    """Delete the settings of the trial. Say no if the trial is still running."""
    if not folder.exists():
        return True
    with only_one_program(folder) as is_not_running:
        if not is_not_running:
            return False
    shutil.rmtree(folder)
    return True


def main(arguments: list[str]) -> int:
    if arguments not in ([], ["--new"]):
        print(__doc__)
        return 2
    if arguments and not forget(TRIAL_FOLDER):
        print("The trial is still running. Choose Quit on its page first.")
        return 1
    print(f"This is a trial. Use invented files only. Its settings are here:\n{TRIAL_FOLDER}")
    return run(PAGE_FOLDER, TRIAL_FOLDER, webbrowser.open)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
