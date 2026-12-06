---
title: "Make a PDF"
order: 10
description: "A report with a heading, a table and a chart, saved as a PDF"
---

# Make a PDF

`a new document` is a page to fill. `add` puts things in it, in order, and `save ... to` saves it as a PDF that
any computer can open and print:

```alankar
sales is a list of (a month with name "January" and sales 120), (a month with name "February" and sales 95), (a month with name "March" and sales 140)
report is a new document
add the heading "Sales, first quarter" to report
add "Sales in thousands of rupees, by month." to report
add the table of sales to report
add the bar chart of sales to report
add the footer "Made with Alankar" to report
save report to "sales.pdf"
show the file "sales.pdf" exists
```

```output
yes
```

Open `sales.pdf`: it has the heading, the sentence, a table with a column for each field (name and sales), a bar
chart of the sales, and the footer at the bottom of the page.

Making a PDF needs nothing extra. To read the text of a PDF, or print one, run `alankar install documents` once
(about 4 MB); then `the text of the PDF "sales.pdf"` and `print the PDF "sales.pdf"` work.
