---
title: "Putting it together"
order: 10
description: "A small real app, an expense tracker, built from everything in lessons 1 to 9"
---

# Lesson 10: Putting it together

You now know the parts of most programs: values and names, decisions, loops, lists, tables and records, your own
sentences, and files. In this lesson they come together in one small app that is useful for real: an **expense
tracker**. You tell it what you spent, and it keeps every expense in a file, lists them, and adds them up by
category.

## The whole program

Here it is, all of it. Read it once from top to bottom; then we go through it part by part.

```alankar
note: An expense tracker. Every expense is kept in expenses.csv, so it is still there next time.

to money of an amount:
    give back "Rs " joined with amount with 2 decimal places

to collect the expenses from a file:
    found is an empty list
    if the file file exists:
        read the file file and call it text
        for each row in split text by lines:
            if row is not "":
                parts is split row by commas
                add (an expense with what item 1 of parts and category item 2 of parts and amount the number in item 3 of parts) to the end of found
    give back found

expenses is collect the expenses from "expenses.csv"
show "Expense tracker. You have " joined with the length of expenses joined with " expenses saved."
show "Commands: add, list, total, quit"
ask "Command?" and call it command

while command is not "quit":
    depending on command:
        when it is "add":
            ask "What was it?" and call it what
            ask "Category (food, travel, fun, ...)?" and call it category
            ask "How much?" and call it typed
            try to amount is the number in typed; if that fails:
                amount is 0
            if amount is more than 0:
                add (an expense with what what and category category and amount amount) to the end of expenses
                add what joined with "," joined with category joined with "," joined with amount to the end of the file expenses.csv
                show "Saved: " joined with what joined with ", " joined with money of amount
            otherwise:
                show "That isn't an amount of money, so nothing was saved."
        when it is "list":
            for each expense in expenses:
                show expense's what joined with " (" joined with expense's category joined with "): " joined with money of expense's amount
        when it is "total":
            totals is an empty table
            for each expense in expenses:
                if expense's category is in totals:
                    set totals for expense's category to totals for expense's category plus expense's amount
                otherwise:
                    totals for expense's category is expense's amount
            for each category in totals:
                show category joined with ": " joined with money of totals for category
            show "Altogether: " joined with money of the sum of (a list of expense's amount for each expense in expenses)
        otherwise:
            show "I know add, list, total and quit."
    ask "Command?" and call it command

show "Goodbye!"
```

Here is one session. The person adds three expenses, makes a typing mistake, lists them, asks for the totals,
and quits:

```input
add
Lunch
food
120
add
Bus ticket
travel
30
add
Snacks
food
forty
add
Snacks
food
45.5
list
total
help
quit
```

```output
Expense tracker. You have 0 expenses saved.
Commands: add, list, total, quit
Command? What was it? Category (food, travel, fun, ...)? How much? Saved: Lunch, Rs 120.00
Command? What was it? Category (food, travel, fun, ...)? How much? Saved: Bus ticket, Rs 30.00
Command? What was it? Category (food, travel, fun, ...)? How much? That isn't an amount of money, so nothing was saved.
Command? What was it? Category (food, travel, fun, ...)? How much? Saved: Snacks, Rs 45.50
Command? Lunch (food): Rs 120.00
Bus ticket (travel): Rs 30.00
Snacks (food): Rs 45.50
Command? food: Rs 165.50
travel: Rs 30.00
Altogether: Rs 195.50
Command? I know add, list, total and quit.
Command? Goodbye!
```

Run it again, and it starts with `You have 3 expenses saved.`: they were read back from `expenses.csv`.

## How it works

**Two taught sentences** (lesson 6) keep the main part short. `money of an amount` writes an amount the same way
everywhere. `collect the expenses from a file` reads the file (lesson 7), and turns each line into a record
(lesson 5) with three fields: `what`, `category` and `amount`. If the file isn't there yet, the list is empty.

**The main loop** (lesson 4) asks for a command and repeats until the command is `quit`. `depending on`
(lesson 3) chooses what to do for each command.

**Adding** asks three questions (lesson 2). The amount is asked as text and turned into a number inside
`try to ...; if that fails:`, so a typing mistake such as `forty` gives a friendly message instead of stopping the
program. Each expense goes into the list, for now, and onto the end of the file, for next time.

**Totals** builds a table (lesson 5), with one total for each category, adding each expense to its category's
total. `a list of expense's amount for each expense in expenses` makes a list of just the amounts, and `the sum
of` adds them up.

## Making it your own

Good programs grow a step at a time. Some ideas, from easier to harder:

1. Add a command `biggest` that shows the most expensive expense.
2. Ask for a monthly budget at the start, and show how much is left after each `add`.
3. Add a command `undo` that removes the last expense (`take the last item from expenses`), and rewrites the
   file without it.
4. Give it a window instead of questions in the terminal (lesson 8): a text box for each part, an `Add` button,
   and a list of the expenses.

## Common mistakes

**Using a field the records don't have.** Every expense has `what`, `category` and `amount`, and Alankar checks
each use:

```alankar mistake
expense is an expense with what "Lunch" and category "food" and amount 120
show expense's price
```

```error
Line 2: 'show expense's price'. An expense has no 'price'. An expense has what and category and amount. Use one of: what, category, amount.
```

**Taking the number in text that isn't a number, without `try`.** The program stops, and says where:

```alankar mistake
typed is "forty"
amount is the number in typed
show amount
```

```error
Line 2: 'amount is the number in typed'. "forty" isn't a number.
```

## Answers

**1.** A `biggest` command, added to the `depending on` (shown here on its own, with three expenses):

```alankar
expenses is a list of (an expense with what "Lunch" and category "food" and amount 120), (an expense with what "Bus" and category "travel" and amount 30), (an expense with what "Book" and category "fun" and amount 250)
biggest is item 1 of expenses
for each expense in expenses:
    if expense's amount is more than biggest's amount:
        biggest is expense
show "Biggest: " joined with biggest's what joined with ", Rs " joined with biggest's amount
```

```output
Biggest: Book, Rs 250
```

**2.** A budget, kept and shown after each expense:

```alankar
ask "Monthly budget?" and call it budget
spent is 0
for each amount in a list of 120, 30, 45.5:
    add amount to spent
    show "Left this month: " joined with budget minus spent with 2 decimal places
```

```input
1000
```

```output
Monthly budget? Left this month: 880.00
Left this month: 850.00
Left this month: 804.50
```

You have finished the lessons. From here, the [cookbook](../cookbook/index.md) has short recipes for common jobs,
and the [reference](../reference/index.md) lists every sentence Alankar knows.
