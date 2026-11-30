"""Editor files generated from the pattern table must never fall out of date."""

import json
from pathlib import Path

from alankar.tools.grammar import render

EDITOR = Path(__file__).parent.parent / "editor" / "vscode"


def test_colouring_grammar_matches_the_pattern_table():
    committed = (EDITOR / "syntaxes" / "alankar.tmLanguage.json").read_text(encoding="utf-8")
    assert committed == render(), (
        "The pattern table changed. Regenerate the grammar with:\n"
        "  python -m alankar.tools.grammar editor/vscode/syntaxes/alankar.tmLanguage.json"
    )


def test_extension_manifest_points_at_real_files():
    manifest = json.loads((EDITOR / "package.json").read_text(encoding="utf-8"))
    for grammar in manifest["contributes"]["grammars"]:
        assert (EDITOR / grammar["path"]).exists()
    for language in manifest["contributes"]["languages"]:
        assert (EDITOR / language["configuration"]).exists()
    assert (EDITOR / manifest["main"]).exists()
