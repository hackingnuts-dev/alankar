"""Every test's files (its programs, the programs built from them, screenshots, saved shapes, ...) go in test-output/
in the project, not the system's temporary folder, so they can be looked at where the project is. The folder is
git-ignored, and pytest empties it at the start of each run (so it holds the last run's files).

Programs Alankar builds for itself while a test runs (alankar run and test, the debugger, the interactive prompt)
go in test-output/builds too, through ALANKAR_WORK_FOLDER (see alankar/workfolders.py): nothing is built in the
temporary folder."""

import os
from pathlib import Path

import pytest

OUTPUT = Path(__file__).resolve().parents[1] / "test-output"


def pytest_configure(config):
    if config.option.basetemp is None:  # (unless the run says where, with --basetemp)
        config.option.basetemp = str(OUTPUT)
    os.environ["ALANKAR_WORK_FOLDER"] = str(Path(config.option.basetemp).resolve() / "builds")


def pytest_collection_modifyitems(config, items):
    """Timing tests (marked 'timing': they measure how fast something runs, so a busy computer can fail them) run
    on their own, after the rest: 'pytest -m timing'. A run that doesn't ask for them leaves them out.

    On Linux, the tests of a pillar that is Windows only for now (alankar/platforms.py) are skipped, saying which
    and what Linux would use; so are the tests marked windows_only (they are about Windows itself)."""
    from alankar.platforms import BY_TEST, on_linux, reason
    if on_linux():
        for item in items:
            entry = BY_TEST.get(Path(str(item.fspath)).name)
            marked = item.get_closest_marker("windows_only")
            if entry is not None:
                item.add_marker(pytest.mark.skip(reason=reason(entry)))
            elif marked is not None:
                item.add_marker(pytest.mark.skip(reason="Windows only: " + (marked.args[0] if marked.args else
                                                                          "it is about Windows itself.")))
    if "timing" in (config.option.markexpr or ""):
        return
    timing = [item for item in items if item.get_closest_marker("timing")]
    if timing:
        config.hook.pytest_deselected(items=timing)
        items[:] = [item for item in items if not item.get_closest_marker("timing")]


@pytest.fixture(autouse=True, scope="session")
def _emptied_first(tmp_path_factory):
    """Empty the output folder before any test builds in it (pytest does, the first time it is asked for it)."""
    tmp_path_factory.getbasetemp()
