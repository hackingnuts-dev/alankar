"""The short Alankar guide for small models, and the hints sent back with a small model's mistakes."""

import pytest

from alankar.ai import write_program
from alankar.ai.compact import (BUDGET_TOKENS, CHARACTERS_PER_TOKEN, CORE_MATHS, CORE_SENTENCES, EXAMPLES,
                                compact_guide, hints_for)
from alankar.compiler import analyse
from alankar.reader.patterns import load_table
from alankar.reader.values import OPERATORS


@pytest.mark.parametrize("request_text, program", EXAMPLES, ids=[e[0][:30] for e in EXAMPLES])
def test_every_worked_program_is_clean(request_text, program):
    analysis = analyse(program)
    assert not analysis.problems and not analysis.warnings, [str(p) for p in analysis.problems]


def test_the_everyday_sentences_and_maths_are_still_in_the_pattern_table():
    names = {s.name for s in load_table().sentences}
    assert set(CORE_SENTENCES) <= names
    written = {o.written for o in OPERATORS}
    assert set(CORE_MATHS) <= written


@pytest.mark.parametrize("request_text", ["", "Add up the whole numbers from 1 to 100 and show the total.",
                                          "draw a bouncing ball in a window", "encrypt a message with a password",
                                          "a website where people book rooms",
                                          "read a csv file of marks and find the highest"])
def test_the_guide_stays_within_its_budget(request_text):
    guide = compact_guide(request_text)
    assert len(guide) <= BUDGET_TOKENS * CHARACTERS_PER_TOKEN
    assert "ask {value} and call it {name}" in guide and "for each {name} from {value} to {value}:" in guide
    assert "a joined with b" in guide and "Worked programs" in guide


def test_the_request_s_own_words_bring_in_what_it_needs():
    assert 'encrypt "my message" with the password p' in compact_guide("encrypt a message with a password")
    assert 'encrypt "my message" with the password p' not in compact_guide("add up 1 to 100")
    website = compact_guide("a website where people book rooms")
    assert "website:" in website and "serve:" in website


def test_a_sentence_that_isn_t_recognised_gets_examples_of_the_right_one():
    assert "'for each number from 1 to 5:'" in hints_for("for i from 1 to 100:")
    assert hints_for("frobnicate the widgets") == ""


class ScriptedAI:
    def __init__(self, *replies: str):
        self.replies = list(replies)
        self.asked: list[list[dict]] = []

    def __call__(self, messages):
        self.asked.append([dict(m) for m in messages])
        return self.replies.pop(0)


def test_a_small_model_is_sent_back_only_its_latest_program_with_hints():
    ai = ScriptedAI("Here is the program:\nfor i from 1 to 100:\n    show i\nThat should work.",
                    "```alankar\ntotal is 0\nfor each i from 1 to 100:\n    add i to totl\nshow total\n```",
                    "```alankar\ntotal is 0\nfor each i from 1 to 100:\n    add i to total\n"
                    "show \"Total: \" joined with total\n```")
    result = write_program("add up 1 to 100", ask=ai, attempts=5, small_model=True)
    assert result.clean and result.attempts == 3
    assert "Worked programs" in ai.asked[0][0]["content"]
    first_feedback = ai.asked[1][-1]["content"]
    assert "Examples of a correct 'for' sentence" in first_feedback
    assert "wasn't inside one ```alankar code block" in first_feedback
    assert ai.asked[1][-2]["content"].startswith("```alankar\n")   # (the program only, not the explanation)
    assert [len(asked) for asked in ai.asked] == [2, 4, 4]
    assert "totl" in ai.asked[2][-1]["content"] and "for i from" not in ai.asked[2][-2]["content"]


def test_hints_are_not_counted_as_mistakes():
    ai = ScriptedAI("for i from 1 to 3:\n    show i", "for i from 1 to 3:\n    show i")
    result = write_program("count", ask=ai, attempts=2, small_model=True)
    assert not result.clean
    assert all(problem.startswith("Line ") for problem in result.problems)


def test_a_large_model_keeps_the_whole_conversation_and_the_full_guide():
    ai = ScriptedAI("shw 1", "shw 2", '```alankar\nshow "One: " joined with 1\n```')
    result = write_program("show one", ask=ai, attempts=3)
    assert result.clean
    assert "Worked programs" not in ai.asked[0][0]["content"]
    assert [len(asked) for asked in ai.asked] == [2, 4, 6]
