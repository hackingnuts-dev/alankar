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


class WindowsOnlyFile(pytest.File):
    """On Linux, the test file of a pillar that is Windows only for now: not even imported (it may load Windows'
    own libraries as it starts), but one test that is skipped, saying which pillar and what Linux would use."""

    def collect(self):
        yield WindowsOnlyTests.from_parent(self, name="Windows only, for now")


class WindowsOnlyTests(pytest.Item):
    def runtest(self):
        from alankar.platforms import BY_TEST, reason
        pytest.skip(reason(BY_TEST[self.path.name]))

    def reportinfo(self):
        return self.path, 0, self.name


def pytest_pycollect_makemodule(module_path, parent):
    from alankar.platforms import BY_TEST, on_linux
    if on_linux() and module_path.name in BY_TEST:
        return WindowsOnlyFile.from_parent(parent, path=module_path)
    return None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """On Linux, a test stopped by a pillar (or part of one) that is Windows only for now is skipped, saying which
    and what Linux would use: alankar/platforms.py says what is, and the build refuses it by its line, so a test
    file needs no marks of its own as a pillar comes over part by part."""
    outcome = yield
    report = outcome.get_result()
    if call.excinfo is None or not report.failed:
        return
    from alankar.platforms import WindowsOnlyForNow, on_linux, reason
    if on_linux() and call.excinfo.errisinstance(WindowsOnlyForNow):
        report.outcome = "skipped"
        report.longrepr = (str(item.path), item.location[1] or 0, "Skipped: " + reason(call.excinfo.value.entry))


def pytest_collection_modifyitems(config, items):
    """Timing tests (marked 'timing': they measure how fast something runs, so a busy computer can fail them) run
    on their own, after the rest: 'pytest -m timing'. A run that doesn't ask for them leaves them out.

    On Linux, the tests marked windows_only are skipped: windows_only("internet") names a pillar that is Windows only
    for now (alankar/platforms.py), used by a test in a file about something else; windows_only("why") is a test
    about Windows itself, such as its Recycle Bin or its programs' version details. (A whole file about such a
    pillar is skipped above.)"""
    from alankar.platforms import BY_KEY, on_linux, reason
    if on_linux():
        for item in items:
            marked = item.get_closest_marker("windows_only")
            if marked is not None:
                why = marked.args[0] if marked.args else "it is about Windows itself."
                item.add_marker(pytest.mark.skip(reason=reason(BY_KEY[why]) if why in BY_KEY else
                                                 "About Windows itself: " + why))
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
