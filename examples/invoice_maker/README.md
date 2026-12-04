# Invoice Maker

The documents and print pillar's milestone: a program, written in Alankar, that asks for a customer and what they
bought, works out the totals in exact decimals, and saves the invoice as a PDF.

```
alankar build invoice_maker.alk
invoice_maker                     asks for each detail, then saves invoices/invoice-1.pdf (invoice-2.pdf next time)
```

Making the PDF needs nothing installed. At the end it offers to print the invoice; printing needs PDFium, once:

```
alankar install documents         (4 MB; it says how big and what licences, and asks first)
```

A session (what was typed is after each question):

```
Invoice Maker

Your business's name: Sharma Traders
Customer's name: Asha Rao
Customer's address (one line): 12 Park Road, Pune 411001
Tax rate in percent (0 for none): 18

What did they buy? Press Enter on an empty line when that's all.
Item: Masala tea, 250 g
  How many? 3
  Price of one: 120.50
Item: चाय का कप
  How many? 6
  Price of one: 45
Item: Gift box
  How many? 1
  Price of one: 0.10
Item:

Saved invoices/invoice-1.pdf.
Print "invoice-1.pdf" (1 page) on the printer "Microsoft Print to PDF"? Type yes to print it, or anything else not to: no
Not printed.
```

The invoice has the business's name as its heading, the invoice's number and today's date on the right, who it is
for, a table of what was bought (numbers lined up on the right), the subtotal, the tax and the total due, and a footer.
Item names may be in Hindi: they are written in Devanagari, with the letters joined as they should be, and can be
copied out of the PDF and searched.

The money is exact: 0.10 plus 0.20 is 0.30, not 0.30000000000000004. Tax is worked out once, on the subtotal, and
rounded to two decimal places (631.60 at 18% is 113.688, so 113.69).

## Printing asks first

`print the PDF file` never prints on its own. It says which PDF, how many pages and which printer, and prints only if
the answer is `yes`. On a computer whose default printer is Microsoft Print to PDF (as on one with no printer
connected), Windows then asks where to save the printed copy.

## How it works

It is about 60 lines. The documents pillar does the work in a few sentences:

- `invoice is a new document` starts an A4 page.
- `add the heading business to invoice`, `add the text ... on the right to invoice` and `add the bold text ...` add
  lines of text.
- `add the table of entries, with the headings "Item", "Quantity", "Price", "Amount" to invoice` makes the table from
  a list of records, a row for each and a column for each field.
- `add the footer ... to invoice` and `save invoice to file` finish it.
- `print the PDF file` offers to print it.

The tests (`tests/test_documents.py`) run it with typed answers, then read the PDF back and check every line.
