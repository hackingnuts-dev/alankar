"""The demo kit (examples/demos) and 'alankar demos', which builds and runs them all."""

from pathlib import Path

import pytest

from alankar.compiler import analyse, read_source
from alankar.tools import demos

DEMOS = Path(__file__).parents[1] / "examples" / "demos"
PROGRAMS = ["desktop_app.alk", "gpu_ai.alk", "website/website.alk", "speed/speed.alk", "model_3d.alk"]


@pytest.mark.parametrize("name", PROGRAMS)
def test_each_demo_is_under_50_lines_and_has_no_mistakes(name):
    path = DEMOS / name
    assert len(path.read_text(encoding="utf-8").splitlines()) < 50
    found = analyse(read_source(path), path=path)
    assert not found.problems, [str(e) for e in found.problems]


def test_the_runner_runs_them_and_writes_nothing_into_the_examples(tmp_path):
    before = sorted(p.relative_to(DEMOS) for p in DEMOS.rglob("*"))
    said = []
    code = demos.main(out=tmp_path / "work", say=said.append)
    text = "\n".join(said)
    assert code == 0, text
    assert "0 failed." in text
    for title in ("A desktop app", "A small website", "Speed against C++"):
        assert title in text
    assert "signed with no name: answered 400" in text and "shown as text, not run" in text
    assert "(both agree)" in text
    assert sorted(p.relative_to(DEMOS) for p in DEMOS.rglob("*")) == before
    if "5. A 3D model (model)\n  skipped" not in text:
        assert (tmp_path / "work" / "phone_stand.stl").is_file()


def test_an_unknown_demo_is_named():
    said = []
    assert demos.main(only="nothing", say=said.append) == 2
    assert "desktop, ai, website, speed, model" in said[0]
