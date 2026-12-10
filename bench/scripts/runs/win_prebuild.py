"""Make only the Windows release's prebuilt bridge, into a scratch copy of the layout, and show which paths it
names."""
import shutil
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1])
shutil.rmtree(out, ignore_errors=True)
package = out / "python" / "Lib" / "site-packages" / "alankar"
package.mkdir(parents=True)
from alankar.tools.release import prebuild_bridges  # noqa: E402
prebuild_bridges(package)
for made in sorted((package / "bridges" / "prebuilt").iterdir()):
    print(made.name, made.stat().st_size)
    subprocess.run([sys.executable, str(Path(__file__).parent / "paths_in.py"), str(made)])
