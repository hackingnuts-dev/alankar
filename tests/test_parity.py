"""`alankar parity` and CONCEPTS.md.

CONCEPTS.md is generated from tests/parity/ by building and running every
concept's program. Comparing it with a fresh run means a concept that stops
working (or starts working) can't go unnoticed.
"""

from pathlib import Path

from alankar.tools import cli
from alankar.tools.parity import (BY_DESIGN, PARITY_DIR, STATUSES, WINDOWS_ONLY, WORKING, load_concepts,
                                   render_markdown, survey)

ROOT = Path(__file__).parent.parent


def test_every_parity_test_is_complete():
    concepts = load_concepts()  # raises if any note line or expected-output file is missing
    assert len(concepts) > 100
    names = [c.name for c in concepts]
    assert len(names) == len(set(names)), "two parity tests describe the same concept"
    for c in concepts:
        assert all(s.startswith("[") and "](" in s for s in c.sources), f"{c.path.name}: sources must be links"


def test_concepts_md_matches_a_fresh_run():
    """CONCEPTS.md is made on Windows. On Linux, the same table, except that a concept that uses a pillar that is
    Windows only for now can't be run there: it must be one that works (on Windows), and is taken as that."""
    committed = (ROOT / "CONCEPTS.md").read_text(encoding="utf-8")
    fresh = survey()
    for concept in fresh:
        if concept.status == WINDOWS_ONLY:
            concept.status = WORKING
    assert committed == render_markdown(fresh), (
        "CONCEPTS.md is out of date (a concept changed status, or tests/parity/ changed). Regenerate it with:\n"
        "  alankar parity --markdown CONCEPTS.md")


def test_by_design_concepts_say_why():
    for c in load_concepts():
        if c.by_design:
            assert len(c.by_design) > 30, f"{c.path.name}: say why it is different by design"


def test_parity_command_prints_the_table_and_total(capsys):
    assert cli.main(["parity"]) == 0
    printed = capsys.readouterr().out
    assert printed.splitlines()[0].split()[:2] == ["Concept", "Languages"]
    assert "Total:" in printed and all(s in printed for s in STATUSES if s != WINDOWS_ONLY)  # (that one: Linux's)
    assert BY_DESIGN in printed
    assert (PARITY_DIR / "lib" / "shapes.alk").exists()
