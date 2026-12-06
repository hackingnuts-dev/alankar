---
title: "Reference: Healthcare scans"
order: 22
description: "Scans (an educational tool)"
generated: true
---

# Healthcare scans

Scans (an educational tool).

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [scan](#scan).

## scan

Marks a point on a scan, or saves one slice of it as a picture (the healthcare pillar: an educational tool, not a medical device). "mark 120, 200 on slice 40 of scan as "a bead"" puts a labelled mark at that point (pixels across and down, from 1, 1 at the top left; slices from 1), which the scan's window and pictures show and "the marks on scan" lists. "save slice 40 of scan to "slice.png"" draws that slice with the scan's contrast ("scan with lung contrast", "scan with contrast from minus 160 to 240") and its marks, as a PNG picture, which says "Educational tool, not a medical device".

Examples:

```alankar fragment
mark 120, 200 on slice 40 of scan as "a bead"
save slice 40 of scan to "slice.png"
```

Every way to write it (the first is the usual one):

- `mark {value} on slice {value} of {value} as {value}`
- `save slice {value} of {value} to {file}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.
