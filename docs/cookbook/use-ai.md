---
title: "Use AI"
order: 9
description: "Ask an AI a question from inside a program"
---

# Use AI

`ask the AI ... and call it ...` sends a question (or a job, such as "Summarise this") to an AI, through
OpenRouter, and gives back its answer as text.

**Setting it up, once:** make an account at openrouter.ai, create a key, and put it in the setting
`OPENROUTER_API_KEY`. On Windows, in PowerShell: `setx OPENROUTER_API_KEY "sk-or-..."`, then open a new terminal.
On Linux, add `export OPENROUTER_API_KEY="sk-or-..."` to `~/.bashrc`. Keep the key secret: never write it in a
program or put it on GitHub. You pay OpenRouter for what the AI does (a short question costs a fraction of a
cent), and `ALANKAR_AI_MODEL` chooses the AI.

Say the AI answers:

```ai-answer
1. Drink a glass of water first thing in the morning.
2. Take a short walk after lunch.
3. Put your phone away an hour before bed.
```

```alankar
ask "What would you like tips about?" and call it topic
question is "Give me three short, practical tips about " joined with topic joined with ". Number them."
try to ask the AI question and call it tips; if that fails:
    tips is "The AI couldn't answer (is OPENROUTER_API_KEY set, and is the internet on?)"
show tips
```

```input
staying healthy
```

```output
What would you like tips about? 1. Drink a glass of water first thing in the morning.
2. Take a short walk after lunch.
3. Put your phone away an hour before bed.
```

How it works: the question is ordinary text, so it can be built from what the person typed. `try` gives a
friendly message if there is no key or no internet.

An AI's answer is different each time, so use it as text to show or save, not as something to compare exactly.
For tests, `while testing, pretend the AI answers "..."` makes `alankar test` use a fixed answer: that is how
this page's example is tested, with the answer above.
