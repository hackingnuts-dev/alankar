---
title: "Reference: The internet and websites"
order: 11
description: "Getting web pages, and making a website"
generated: true
---

# The internet and websites

Getting web pages, and making a website.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [get](#get), [serve](#serve), [request](#request), [reply](#reply), [website](#website), [live](#live).

## get

Gets the web page (or anything else) at a web address, and gives its text a name ("and call it ..."; without that, it is called page). If there is no answer, or the answer is an error such as 404 (not found), that is a failure (see "try to"). 'send booking to the page at "/book" and call it answer' sends a value there and gets the answer the same way: a record, a list or a table is sent as JSON (a website reads it with "the form's guest"), text as it is. From a page, an address of its own website, such as "/book", is enough.

Examples:

```alankar fragment
get the page at "https://example.com" and call it home
get the page at address
send booking to the page at "http://localhost:8000/book" and call it answer
```

Every way to write it (the first is the usual one):

- `send {value} to the page at {value} and call it {name}`
- `send {value} to the page at {value}`
- `get the page at {value} and call it {name}`
- `get the page at {value}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## serve

Makes the program a website: it listens for browsers (and other programs) on the port given, from this line on, and answers them after the program's other steps are done, for as long as it runs (Ctrl+C stops it, and so does "stop the website"). Each address it answers has steps of its own ("when someone asks for /orders:"); requests are answered one at a time, in the order they come, so steps never get in each other's way. "from the folder site" also serves the files in that folder (pictures, style sheets, pages): a request for /logo.png gets site/logo.png. Open http://localhost:8000 in a browser to see it. Only this computer can reach the website (it listens on 127.0.0.1, so Windows' firewall doesn't ask about it); "to the whole network" lets other computers reach it too, at this computer's address (Windows asks the first time whether to allow that).

Examples:

```alankar fragment
serve a website on port 8000
serve a website on port 8000 from the folder site
serve a website on port 8000 to the whole network
```

Every way to write it (the first is the usual one):

- `serve a website on port {value} from the folder {file} to the whole network`
- `serve a website on port {value} to the whole network`
- `serve a website on port {value} from the folder {file}`
- `serve a website on port {value}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.

## request

The steps moved in below it answer a request for one address of the website ("serve a website on port 8000"), each time one comes; they end with a "reply". "asks for" is a browser opening the address (a link, or typing it in); "sends a form to" is a form being sent there, or a program sending data. Inside, "the form's guest" is what was typed in the form's box named guest (or given in the address, /rooms?night=3, or as JSON, {"guest": "Asha"}), as text ("" if it isn't there), and "request's path", "request's method" and "request's body" say what was asked. A mistake while answering (dividing by zero, text that isn't a number) answers that request with an error page, says what went wrong, and the website carries on. Written at the left edge. An address is written as it is, starting with /: /, /orders, /rooms/list.

Examples:

```alankar fragment
when someone asks for /orders:
when someone asks for /:
when someone sends a form to /book:
```

Every way to write it (the first is the usual one):

- `when someone asks for {value}:`
- `when someone sends a form to {value}:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## reply

Answers the request whose steps it is in. 'reply with "<h1>Hello</h1>"' answers with a page (text starting with < is a web page; other text is plain text); a record, a list or a table is answered as JSON ('reply with every booking'), as is "... as JSON". ', status 404' sends that status too ('reply with "No such room", status 404'). 'reply with the page rooms.html' answers with that page, kept next to the program and read when the program is built: in it, {{ value }} is filled in with an Alankar value (made safe to show, so text typed by a visitor can never become part of the page), {{ for each room in rooms }} ... {{ end }} repeats what is between for each item, and {{ if ... }} ... {{ otherwise }} ... {{ end }} chooses. 'reply with the file logo.png' answers with a file as it is. 'reply by going to /rooms' sends the browser to another address (after a form is sent, so going back doesn't send it again). The steps after a reply still run, but a request is answered only once.

Examples:

```alankar fragment
reply with "<h1>Welcome</h1>"
reply with every order
reply with "No such room", status 404
reply with the page rooms.html
reply with the file logo.png
reply by going to /rooms
```

Every way to write it (the first is the usual one):

- `reply with the page {file}`
- `reply with the file {file}`
- `reply by going to {value}`
- `reply with {value}, status {value}`
- `reply with {value}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.

## website

"stop the website" stops answering requests once this one is answered, and the program carries on after its other steps (and ends, unless something else keeps it going).

Examples:

```alankar fragment
stop the website
```

Every way to write it (the first is the usual one):

- `stop the website`

## live

Live connections, which stay open so messages can go both ways at any time (a chat, a live score, a shared board). "open a live connection to "ws://localhost:8000/chat" and call it chat" connects to a website ('when a message arrives at /chat:'; in a page, an address of its own website, such as "/chat", is enough); it fails if nothing answers (see "try to"). 'send "hi" to chat' sends a message (text, or a number shown as text); "close chat" closes it. The steps under "when a message arrives from chat:" run each time a message comes, after the program's other steps, with the message, as text, under the name message; the program waits for messages until its connections have closed (a program with a window, until the window is closed). A website answers live connections at an address with "when a message arrives at /chat:" (at the left edge, like "when someone asks for"): its steps run for each message, with message and connection (the one it came on: 'send "got it" to connection'), and "send message to everyone at /chat" sends to every connection there.

Examples:

```alankar fragment
open a live connection to "ws://localhost:8000/chat" and call it chat
when a message arrives from chat:
when a message arrives at /chat:
send message to everyone at /chat
```

Every way to write it (the first is the usual one):

- `open a live connection to {value} and call it {name}`
- `send {value} to everyone at {value}`
- `when a message arrives from {name}:`
- `when a message arrives at {value}:`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.
