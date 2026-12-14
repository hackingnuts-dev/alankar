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


def test_the_website_demo_uses_a_free_port_when_another_program_has_its_own(tmp_path,
                                                                            another_program_holding_a_port):
    import shutil
    port, _ = another_program_holding_a_port   # (a stand-in, conftest.py: started and stopped by this test)
    assert not demos.port_free(port)
    before = (DEMOS / "website" / "website.alk").read_text(encoding="utf-8")
    work = tmp_path / "work"
    shutil.copytree(DEMOS / "website", work / "website")
    copy = work / "website" / "website.alk"   # (the work copy asks for the port the stand-in holds)
    copy.write_text(before.replace(f"port {demos.PORT}", f"port {port}"), encoding="utf-8")
    said = []
    demos.website(work, said.append)
    text = "\n".join(said)
    used = int(text.split("so this run uses port ")[1].split()[0])
    assert f"port {port} is in use by another program on this computer, so this run uses port {used}" in text
    assert used != port and f"serve a website on port {used}" in (work / "website" / "website.alk").read_text(
        encoding="utf-8")
    assert "with Ada's entry, and the code in it shown as text, not run" in text
    assert (DEMOS / "website" / "website.alk").read_text(encoding="utf-8") == before   # (the example as it was)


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
