"""The concept catalogue's page: docs/concept-catalogue.md, made from docs/concept-catalogue.toml.

    python -m alankar.tools.catalogue           write the page
    python -m alankar.tools.catalogue --check   only say whether it is up to date (exit code 1 if not)
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

from ..own_folder import OWN_FOLDER

DATA = OWN_FOLDER / "docs" / "concept-catalogue.toml"
PAGE = OWN_FOLDER / "docs" / "concept-catalogue.md"
PARTS = ("block", "sentences", "example", "template", "simulation", "docs")
KINDS = {"embedded": ("Embedded design", "steps 2 and 3"), "system design": ("System design", "steps 9 and 10")}


def load(path: Path = DATA) -> list[dict]:
    with open(path, "rb") as f:
        areas = tomllib.load(f)["area"]
    for area in areas:
        if area.get("kind") not in KINDS:
            raise ValueError(f"{area.get('name')}: kind should be one of {', '.join(KINDS)}")
        for concept in area["concepts"]:
            unknown = set(concept.get("done", [])) - set(PARTS)
            if unknown:
                raise ValueError(f"{concept['name']}: no part called {', '.join(sorted(unknown))}")
            if "template" in concept.get("done", []) and not concept.get("template"):
                raise ValueError(f"{concept['name']}: a template is marked done, but it doesn't take one")
    return areas


def wanted(concept: dict) -> list[str]:
    return [part for part in PARTS if part != "template" or concept.get("template")]


def complete(concept: dict) -> bool:
    return set(wanted(concept)) <= set(concept.get("done", []))


def state(concept: dict) -> str:
    if complete(concept):
        return "**complete**"
    done = len(set(concept.get("done", [])) & set(wanted(concept)))
    return f"{done} of {len(wanted(concept))}" if done else "not started"


def page(areas: list[dict]) -> str:
    every = [c for a in areas for c in a["concepts"]]
    lines = ["# The concept catalogue", "",
             "Every well-known system design and embedded design concept, each made part of Alankar. Made from "
             "[concept-catalogue.toml](concept-catalogue.toml) by `python -m alankar.tools.catalogue`: change that "
             "file, then run it. A living list: a concept found missing is added.", "",
             "A concept is complete when it has:",
             "- **a building block** built into Alankar;",
             "- **plain-English sentences** for it;",
             "- **a runnable example**, tested (and **a template** where one fits: marked — where it doesn't);",
             "- **a simulation** that shows it working, and failing;",
             "- **a docs page** with its trade-offs.", "",
             "Embedded concepts are built with roadmap steps 2 and 3, system design with steps 9 and 10 "
             "([plan-roadmap-2027.md](plan-roadmap-2027.md)).", "",
             f"**{sum(map(complete, every))} of {len(every)} concepts complete.**", "",
             "| Area | Kind | Concepts | Complete | Started |", "|---|---|---|---|---|"]
    for area in areas:
        concepts = area["concepts"]
        started = sum(1 for c in concepts if c.get("done") and not complete(c))
        lines.append(f"| [{area['name']}](#{_anchor(area['name'])}) | {KINDS[area['kind']][0]} | {len(concepts)} | "
                     f"{sum(map(complete, concepts))} | {started} |")
    for kind, (title, steps) in KINDS.items():
        lines += ["", f"## {title} (built with {steps})"]
        for area in (a for a in areas if a["kind"] == kind):
            lines += ["", f"### {area['name']}", ""]
            if area.get("note"):
                lines += [area["note"], ""]
            lines += ["| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |",
                      "|---|---|---|---|---|---|---|---|---|"]
            for concept in area["concepts"]:
                done = set(concept.get("done", []))
                marks = ["—" if part == "template" and not concept.get("template") else
                         ("✓" if part in done else " ") for part in PARTS]
                lines.append(f"| {concept['name']} | {' | '.join(marks)} | {state(concept)} | "
                             f"{concept.get('note', '')} |")
    return "\n".join(lines) + "\n"


def _anchor(title: str) -> str:
    return "".join(ch for ch in title.lower().replace(" ", "-") if ch.isalnum() or ch == "-")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    text = page(load())
    if "--check" in argv:
        current = PAGE.exists() and PAGE.read_text(encoding="utf-8") == text
        print("The catalogue's page is up to date." if current else
              "docs/concept-catalogue.md is out of date: run 'python -m alankar.tools.catalogue'.")
        return 0 if current else 1
    PAGE.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {PAGE}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
