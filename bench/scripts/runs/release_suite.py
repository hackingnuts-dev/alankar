"""Run the full suite with a release's own Python: release_suite.py RELEASE TOOLS REPO BASETEMP [pytest args]."""
import subprocess
import sys
from pathlib import Path

release, tools, repo, basetemp = (Path(a).resolve() for a in sys.argv[1:5])
sys.path.append(str(tools))   # (the test tools, for this run only)

import alankar  # noqa: E402
import pytest  # noqa: E402

try:
    commit = subprocess.run(["git", "-C", str(repo), "log", "-1", "--oneline"], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL).stdout.strip()
except OSError:
    commit = ""
commit = commit or "(from git archive) " + (repo / "COMMIT").read_text(encoding="utf-8").strip()
print(commit)
print("python:", sys.executable, sys.version.split()[0])
print("alankar:", alankar.__file__)
print("pytest:", pytest.__file__, flush=True)
if not (Path(sys.executable).resolve().is_relative_to(release)
        and Path(alankar.__file__).resolve().is_relative_to(release)):
    sys.exit("not the release's Python and Alankar")
only = [str(repo / "tests" / a) for a in sys.argv[5:] if a.endswith(".py")]   # (test files: only those)
rest = [a for a in sys.argv[5:] if not a.endswith(".py")]
sys.exit(pytest.main([*(only or [str(repo / "tests")]), "-q", "-p", "no:cacheprovider", "-rs",
                      f"--basetemp={basetemp}", *rest]))
