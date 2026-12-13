"""A short Alankar guide for small models (about 8,000 tokens, where the full one is about 45,000).

A model running on the person's own computer (Ollama, LM Studio) has a small memory and pays for every token of
the guide in time: the full guide takes minutes to read and crowds out its thinking. This one keeps the rules that
matter most, the everyday sentences and maths in full (from the same pattern table the full guide uses, so they
can't drift apart), a few worked programs that the tests check with the real compiler, and then whichever other
sentences and maths the request's own words point at, until the budget is used up.
"""

from __future__ import annotations

import re

from ..reader.patterns import PatternTable, load_table
from ..reader.values import OPERATORS
from .games import games_section, is_game

BUDGET_TOKENS = 8000
CHARACTERS_PER_TOKEN = 4.0       # (the same rough rule as the cost estimate)
MAX_ENTRY = 2500                 # characters: a bigger entry would take a sixth of the extra room on its own

# The sentences almost every program needs, in the order a beginner meets them.
CORE_SENTENCES = ("show", "set", "ask", "add", "subtract", "multiply", "divide", "if", "otherwise", "while",
                  "repeat", "for", "teach", "give", "depending", "when", "try", "fail", "stop", "skip", "always",
                  "write", "read", "append", "wait", "test")

# The maths and values almost every program needs (by how each is written in the table).
CORE_MATHS = ("a plus b", "a minus b", "a times b", "a divided by b", "a to the power of b", "a squared",
              "the whole part of a divided by b", "the remainder of a divided by b", "a joined with b", "a is b",
              "a is more than b", "a is in b", "a and b", "a or b", "not a", "yes, no",
              'a table of "pen" to 15, "book" to 120', "a list of 70, 85, 90", "the length of scores",
              "item 2 of scores", 'a person with name "Asha" and age 20', "student's name", "x with 2 decimal places",
              "split x by commas", "the number in x", "a random whole number from 1 to 6",
              "a if condition, otherwise b",
              "every score in scores that is more than 50", "scores sorted from smallest to largest",
              "the square root of x", "x rounded", "a new line", "nothing", "x, or y if nothing",
              "the average of scores", "( ... )")

RULES = """You write programs in Alankar, a programming language made of plain English sentences.
Use ONLY the sentences and maths listed below: anything else (print, =, +, for i in range, brackets for calls,
semicolons at line ends) does not exist in Alankar and will be refused.

The rules that matter most:
- One sentence per line. A sentence ending with a colon (if, otherwise, while, for each, repeat, depending on,
  when, teaching a sentence) owns the lines below it, moved in by exactly four spaces. Nothing else is moved in.
- Give a name a value with 'is': 'total is 0'. Change it with 'set total to total plus 1' or 'add 1 to total'.
  A name is one word (letters, digits, underscores) and keeps one kind of value (text or number) all its life.
- Maths is in words: plus, minus, times, divided by. Comparisons too: 'is', 'is not', 'is more than',
  'is less than', 'is at least', 'is at most'. Never + - * / = < >. Numbers stay as digits: 'minus 600',
  never 'minus six hundred'.
- Text goes in double quotes: "like this". Join text and numbers with 'joined with':
  show "Total: " joined with total
- Counting: 'for each number from 1 to 10:' (both ends included). Going through a list: 'for each item in items:'.
- Ask the person for anything they would type in (their name, the numbers to use): ask "How many?" and call it n.
  Never make up example values for things the person should type.
- Label what you show: show "Total: " joined with total (not just: show total). Add 'with 2 decimal places'
  only to money and other decimals (an average, a price), never to a whole number such as a count or a sum
  of whole numbers.
- A line starting with "note:" is a comment for people.
- A taught sentence ('to double a number:') gives its answer with 'give back'; teach it at the left edge and
  add a 'test that double 21 is 42' line for it.
- Something that can go wrong goes on ONE line: 'try to read the file notes.txt and call it text; if that fails:'
  with the friendly message moved in below it.

Reply with the complete program only, inside one ```alankar code block. Write no explanation before or after it:
every line outside the block is thrown away, and every line inside it must be Alankar.
If the request truly can't be done with these sentences, reply with one line starting with "CANNOT:" and a short
reason."""

# Worked programs: each is checked by the real compiler in the tests (tests/test_ai_compact.py).
EXAMPLES = (
    ("Ask the person's name and age, greet them and say whether they are an adult.",
     '''note: Greet the person and say whether they are an adult.
ask "What is your name?" and call it name
ask "How old are you?" and call it age as a whole number
show "Hello, " joined with name
if age is at least 18:
    show "You are an adult."
otherwise:
    show "You are " joined with 18 minus age joined with " years away from 18."
'''),
    ("Add up a shopping list and show the total.",
     '''note: Add up a shopping list and show the total with 2 decimal places.
prices is a list of 2.5, 3.75, 1.2
total is 0
for each price in prices:
    add price to total
show "Items: " joined with the length of prices
show "Total: " joined with total with 2 decimal places
'''),
    ("Count down from 10, then show the squares of 1 to 5.",
     '''note: Count down from 10, then show the squares of 1 to 5.
for each number from 10 down to 1:
    show number
show "Lift off!"
for each n from 1 to 5:
    show n joined with " squared is " joined with n times n
'''),
    ("Keep asking for numbers until 0 is typed, then show the average.",
     '''note: Keep asking for numbers until 0 is typed, then show how many and their average.
count is 0
sum is 0
ask "A number (0 to stop):" and call it number as a decimal
while number is not 0:
    add 1 to count
    add number to sum
    ask "A number (0 to stop):" and call it number as a decimal
if count is more than 0:
    show "Numbers: " joined with count
    show "Average: " joined with sum divided by count with 2 decimal places
otherwise:
    show "No numbers were typed."
'''),
    ("Work out the factorial of a number the person chooses.",
     '''note: Teach a sentence that works out a factorial, test it, and use it.
to factorial a number:
    result is 1
    for each i from 1 to number:
        multiply result by i
    give back result
test that factorial 5 is 120
ask "Which number?" and call it n as a whole number
show "The factorial of " joined with n joined with " is " joined with factorial n
'''),
    ("Turn a mark into a grade and keep the marks in a file.",
     '''note: Turn a mark into a grade, and keep the marks in a file.
ask "Mark out of 100?" and call it mark as a whole number
depending on mark:
    when it is from 90 to 100:
        show "Grade: A"
    when it is from 70 to 89:
        show "Grade: B"
    otherwise:
        show "Grade: C"
add mark joined with "" to the end of the file marks.txt
saved is ""
try to read the file marks.txt and call it saved; if that fails:
    show "The marks file couldn't be read."
show "Marks so far:" joined with a new line joined with saved
'''),
    ("Keep books with their stars and show the ones worth reading.",
     '''note: A record for each book, a list of them, and the ones worth reading.
first is a book with title "Dune" and stars 5
second is a book with title "Emma" and stars 3
books is a list of first, second
good is every book in books whose stars are at least 4
for each book in good:
    show "Worth reading: " joined with book's title
'''),
)

_SMALL = {"the", "and", "with", "that", "this", "then", "from", "into", "show", "each", "what", "when", "them",
          "their", "they", "have", "will", "would", "should", "program", "write", "make", "number", "numbers",
          "whole", "total", "some", "every", "list", "about", "only", "also", "your", "there"}


def _sentence_text(s) -> str:
    forms = "\n".join(f"    {f.written}" for f in s.forms)
    examples = "\n".join(f"    {e}" for e in s.examples)
    return f"{s.name}: {s.meaning}\n  Forms (the first is the usual one):\n{forms}\n  Examples:\n{examples}"


def _maths_text(o) -> str:
    return f"  {o.written}: {o.meaning}\n    example: {o.example}"


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 3 and w not in _SMALL}


def compact_guide(description: str = "", table: PatternTable | None = None,
                  budget_tokens: int = BUDGET_TOKENS) -> str:
    """The short guide: rules, the everyday sentences and maths, worked programs, then what the request points at."""
    table = table or load_table()
    budget = int(budget_tokens * CHARACTERS_PER_TOKEN)
    core_sentences = [s for name in CORE_SENTENCES for s in table.sentences if s.name == name]
    by_written = {o.written: o for o in OPERATORS}
    core_maths = [by_written[w] for w in CORE_MATHS if w in by_written]
    worked = "\n\n".join(f"Request: {request}\n```alankar\n{program}```" for request, program in EXAMPLES)
    # (a game, asked for or being fixed: the games section too, on top of the budget, so it crowds out nothing)
    game = f"\n\n{games_section()}" if is_game(description) else ""
    budget += len(game)

    def assemble(sentences, maths) -> str:
        return (f"{RULES}\n\nThe sentences:\n\n" + "\n\n".join(_sentence_text(s) for s in sentences)
                + "\n\nMaths and joining, inside any value:\n\n" + "\n".join(_maths_text(o) for o in maths)
                + f"\n\nWorked programs (requests and the programs that answer them):\n\n{worked}{game}\n\n"
                + "Reply with the complete program only, inside one ```alankar code block.")

    sentences, maths = list(core_sentences), list(core_maths)
    # Words the everyday sentences already cover ('file', 'read') point at nothing new.
    covered = _words(" ".join(f.written for s in core_sentences for f in s.forms)
                     + " " + " ".join(o.written + " " + o.example for o in core_maths))
    wanted = _words(description) - covered
    if wanted:
        def score(text: str) -> int:
            return len(wanted & _words(text))
        # Matched on what is written (the name and the forms), not the explanation, so a long entry that merely
        # mentions a word doesn't win; an entry too big for a small guide (a whole pillar's robot sentences) is left
        # out.
        extra = sorted([(score(s.name + " " + " ".join(f.written for f in s.forms)), len(_sentence_text(s)),
                         "sentence", s) for s in table.sentences
                        if s not in core_sentences and len(_sentence_text(s)) <= MAX_ENTRY]
                       + [(score(o.written + " " + o.example), len(_maths_text(o)), "maths", o) for o in OPERATORS
                          if o not in core_maths and len(_maths_text(o)) <= MAX_ENTRY],
                       key=lambda item: (-item[0], item[1]))
        for points, _i, kind, item in extra:
            if points == 0:
                break
            trial = (sentences + [item], maths) if kind == "sentence" else (sentences, maths + [item])
            if len(assemble(*trial)) <= budget:
                sentences, maths = trial
    return assemble(sentences, maths)


def hints_for(problem_line: str, table: PatternTable | None = None) -> str:
    """For a line the checker couldn't recognise: examples of the sentence its first word starts, if there is one."""
    first = (problem_line.strip().split() or [""])[0].lower().rstrip(":")
    if not first:
        return ""
    table = table or load_table()
    for s in table.sentences:
        if s.name == first or any(f.written.split()[0].lower() == first for f in s.forms):
            return "Examples of a correct '" + first + "' sentence: " + "; ".join(f"'{e}'" for e in s.examples[:3])
    return ""
