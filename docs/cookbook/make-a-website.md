---
title: "Make a website"
order: 11
description: "A small website that answers in the browser, with a form"
---

# Make a website

A program can be a website. This one has a home page with a form, and answers the form:

```alankar build-only
serve a website on port 8000

when someone asks for /:
    reply with "<h1>Hello!</h1><form action='/greet'><input name='name' placeholder='Your name'><button>Greet me</button></form>"

when someone asks for /greet:
    reply with "<h1>Hello, " joined with the form's name joined with "!</h1><a href='/'>Back</a>"
```

Run it, open `http://localhost:8000` in a browser, type a name, and click the button.

How it works: `serve a website on port 8000` makes the program a website on this computer. Each
`when someone asks for ...:` answers one address, and `reply with` sends the page back; text that starts with `<`
is a web page (HTML). `the form's name` is what was typed in the form's box called `name`.

To keep data between visits (bookings, orders, messages), `remember` it with `keep what is remembered` at the top:
see the reference's [lists and records](../reference/lists-and-records.md#remember).

(The tests build this recipe without running it, because a website runs until it is stopped.)
