# How the documentation is written

The learning documentation (the [README](../README.md), [the lessons](learn/index.md), [the cookbook](cookbook/index.md)
and [the reference](reference/index.md)) is written so that the documentation website can use the files as they
are, and so that it can never be wrong. This page is for people adding to it, and for building the website.

## Every page

- Plain Markdown, with relative links between pages (`../cookbook/use-ai.md`). A test checks every link leads to a
  file that is there.
- A header (front matter) at the top, which a test checks for:

  ```yaml
  ---
  title: "Decisions"
  order: 3
  description: "Doing different steps in different cases"
  ---
  ```

  `order` places the page in its section (0 for the section's index page); the reference's pages also have
  `generated: true`.
- Simple English, for people who have never programmed: short sentences, one idea at a time, every new word
  explained the first time.

## Examples are tested

`tests/test_learning_docs.py` builds and runs every example, and checks what it shows. An example is a fenced
block whose first word is `alankar`, and the blocks next to it say what happens:

| Block | Meaning |
| --- | --- |
| ` ```alankar ` | A program. It is built and run; the ` ```output ` block after it must be exactly what it shows. |
| ` ```input ` | (after the program) What the person types, one answer a line. |
| ` ```output ` | (after the program) What it shows. Typed answers don't appear in it. |
| ` ```alankar mistake ` | A program with a mistake. The ` ```error ` block after it must be exactly Alankar's message. |
| ` ```error ` | (after a mistake) The message, found when the program is checked, or as it stops while running. |
| ` ```alankar build-only ` | Built, not run, for a program a test can't run on every computer: it opens a window, waits for keys, is a website, or adds a schedule. The page says so in words next to it. |
| ` ```file sales.csv ` | (before the program) A file the program reads, put beside it first. |
| ` ```page https://... ` | (before the program) What the web page at that address gives it. |
| ` ```ai-answer ` | (before the program) What the AI answers it. |

`page` and `ai-answer` use Alankar's own `while testing, pretend ...` sentences, so programs that use the internet
or an AI run for real in the tests, on any computer, with no internet and no key, and their output is checked.
Those lines go in front of the program, and the test takes them off the line numbers in messages, so an
` ```error ` block shows the line numbers the page's own program has. Each ` ```page ` or ` ```ai-answer ` block
belongs to the one example after it: give the next example its own if it needs one.

For the website: show ` ```alankar ` blocks as code (with Alankar's colours), ` ```output ` and ` ```error ` as
what appears in the terminal, ` ```input ` as what the person types, and ` ```file `, ` ```page ` and
` ```ai-answer ` with their name or address as a caption. The words after `alankar` (`mistake`, `build-only`) are
for the tests; the website may mark a mistake in red. These are the places for the website's "try it" boxes:
every ` ```alankar ` block is a whole program.

## The reference is generated

`docs/reference/` is made from Alankar's own tables, `alankar/patterns/core.patterns` (every sentence) and
`alankar/reader/values.py` (everything that can go inside a value), by:

    python -m alankar.tools.reference

Don't edit it by hand. A test fails when it is out of date, and when a sentence in the table has no topic: add new
ones to `TOPICS` in `alankar/tools/reference.py`.
