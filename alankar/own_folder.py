"""Alankar's own folder: where its files beside the package are (bench/, examples/, tests/parity/, docs/reference/,
CONCEPTS.md, requirements.lock).

- Run from its source, it is the folder with pyproject.toml, which holds the alankar package.
- In a self-contained Alankar (alankar/tools/release.py), the package is inside the private Python
  (python/Lib/site-packages/alankar on Windows, python/lib/python3.X/site-packages/alankar on Linux), and the
  folder is the release's own, the one with the launcher (alankar.cmd, or bin/alankar); the release copies those
  files there (release.SHIPPED).
"""

from pathlib import Path

PACKAGE = Path(__file__).resolve().parent


def find(package: Path = PACKAGE) -> Path:
    for folder in package.parents:
        if (folder / "pyproject.toml").is_file() and (folder / "alankar") == package:
            return folder
        if ((folder / "alankar.cmd").is_file() or (folder / "bin" / "alankar").is_file()) \
                and (folder / "python") in package.parents:   # (a release's own Python holds the package)
            return folder
    return package.parent   # (installed some other way, such as a wheel: these files aren't there)


OWN_FOLDER = find()
