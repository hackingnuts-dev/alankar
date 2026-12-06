---
title: "Reference: Documents and printing"
order: 20
description: "Printing"
generated: true
---

# Documents and printing

Printing.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [printing](#printing).

## printing

Prints a PDF (the documents and print pillar; needs 'alankar install documents'), on the default printer unless another is named, at its true size. It always asks first, saying which PDF, how many pages and which printer, and prints only if the answer is yes. "to the file" prints with Windows' own Microsoft Print to PDF into a new PDF file, so nothing goes to paper.

Examples:

```alankar fragment
print the PDF "invoice.pdf"
print the PDF "labels.pdf" on the printer "Office printer"
print the PDF "invoice.pdf" to the file "printed.pdf"
```

Every way to write it (the first is the usual one):

- `print the pdf {value} on the printer {value}`
- `print the pdf {value} to the file {value}`
- `print the pdf {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.
