---
title: "Count words in a file"
order: 5
description: "Find how often each word appears in a text, and the most common ones"
---

# Count words in a file

Say `story.txt` holds:

```file story.txt
The cat sat on the mat. The dog sat on the log.
The cat and the dog are friends.
```

This counts every word, ignoring capitals and full stops, and shows the three most common:

```alankar
read the file story.txt and call it text
text is text in small letters with "." replaced by "" with a new line replaced by " "
words is every word in split text by spaces that is not ""
counts is count each word in words
show "Words: " joined with the length of words
show "Different words: " joined with the length of counts
tallies is a list of (a tally with word w and times counts for w) for each w in the keys of counts
show "Most common:"
for each tally in items 1 to 3 of (tallies sorted by times from largest to smallest):
    show "  " joined with tally's word joined with ": " joined with tally's times
```

```output
Words: 19
Different words: 10
Most common:
  the: 6
  cat: 2
  sat: 2
```

(`cat`, `sat`, `on` and `dog` all appear twice; words that appear as often keep the order they were first seen
in.)

How it works: the text is put in small letters, so `The` and `the` count as one word, and full stops and line
breaks are taken out. `count each` makes a table of each word and how often it appears. To sort them by how
often, the table becomes a list of records, each with a `word` and its `times`.
