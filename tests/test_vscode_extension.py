"""The VS Code extension finds the installed Alankar: its own tests (editor/vscode/test, run by Node's test runner,
with VS Code's API stood in for). Node.js is for developing the extension only: without it these are skipped."""

import shutil
import subprocess

import pytest

from alankar.own_folder import OWN_FOLDER

EXTENSION = OWN_FOLDER / "editor" / "vscode"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js (development only)")
def test_the_extension_finds_alankar_s_python():
    if not (EXTENSION / "test").is_dir():
        pytest.skip("Alankar's source only")
    done = subprocess.run(["node", "--test", "--test-reporter=tap", "test/**/*.test.js"], cwd=EXTENSION,
                          capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "# fail 0" in done.stdout and "# pass 0" not in done.stdout, done.stdout
