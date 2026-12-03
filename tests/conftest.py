"""Every test's files (its programs, the programs built from them, screenshots, saved shapes, ...) go in test-output/
in the project, not the system's temporary folder, so they can be looked at where the project is. The folder is
git-ignored, and pytest empties it at the start of each run (so it holds the last run's files)."""

from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "test-output"


def pytest_configure(config):
    if config.option.basetemp is None:  # (unless the run says where, with --basetemp)
        config.option.basetemp = str(OUTPUT)
