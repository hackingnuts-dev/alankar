# Automation: what Alankar does on the computer, and what it never does

Everything in this pillar is part of Windows: moving files, the Recycle Bin, and UI Automation, the interface screen
readers use to read and work other programs' windows. Nothing is downloaded and nothing is redistributed, so there
are no licences to record. Nothing needs an administrator.

## The rules

These are built into the bridge (`alankar/bridges/automation`), not left to the program, so a program can't turn
them off:

1. **Changes to files are shown and agreed to first.** Moving and renaming are written only inside `plan these
   changes:`. Inside a plan, copying, deleting and making folders are planned too, and writing a file isn't allowed.
   At the end of the plan every change is listed. Nothing is changed unless the person types `yes`. The checker
   refuses a program that breaks these rules before it is built.
2. **Nothing is overwritten.** A file going where one of the same name already is gets its own name, `a (2).jpg`, and
   the plan says so. A move or copy that would still overwrite something (because a file appeared after the plan was
   shown) fails instead.
3. **It can be undone.** What a plan did is written to an undo file (`changes.undo`, or the one the program names).
   `undo the changes in "..."` shows what it would do, asks, moves each file back, deletes the copies (to the
   Recycle Bin) and removes the folders the plan made, if they are empty. Deleted files go to the Recycle Bin, and
   the person restores them from there.
4. **Clicks and keys that could change or send something are asked about.** Before each `click`, and each `press`
   other than keys that only move around (Tab, Shift+Tab, the arrows, Home, End, Page Up, Page Down and Escape), the person is asked.
   `all` agrees for the rest of that run. Typing into a box is not asked about, because nothing is sent until a
   button is clicked or Enter is pressed. A line break typed into a one-line box, which would press Enter, is
   refused.
5. **Passwords are never typed or read.** A password box, or any box whose name sounds secret (password, passcode,
   passphrase, PIN, secret, OTP, one-time code, security code, CVV, CVC), is refused for typing, filling in and reading. The person types
   those themselves.
6. **Never on websites.** Web browsers (Chrome, Edge, Firefox, Opera, Brave, Vivaldi, Internet Explorer, Tor and others, and WebView2)
   are refused when opened or found. Inside other programs, web content (Chromium, Gecko or WebView frameworks) and
   links are refused too.
7. **The Windows key is never pressed**, because it can start anything.

Outside a plan, `delete the file` and `copy the file` don't ask, but they are made safe:

- `delete the file "old.txt"` puts the file in the Recycle Bin, so it can be restored from there. Only
  `delete the file "old.txt" permanently` removes it for good.
- `copy the file "a.txt" to "b.txt"` never overwrites: if "b.txt" is there already, the copy fails (see `try to`).
  Only `copy the file "a.txt" to "b.txt", replacing it` puts the copy in place of the file that is there.

Inside a plan they are planned like everything else. `permanently` and `, replacing it` aren't allowed there,
because a plan can always be undone and never overwrites anything.

## How a program is found

`open the program "notepad"` starts it the way the Run box would, then waits up to about 15 seconds for a new window that
belongs to the started process (or to a program with the same file name, since some programs hand their window to
another process). `the window titled "Order form"` finds an open window whose title contains those words.

Boxes are found by their name, which is usually what their label says (`"Name"` for a box labelled `Name:`). Buttons,
menu items, tabs and tick boxes are found by their text. `show the controls in w` lists every name a window offers.
If a name isn't found within a few seconds, the step fails and its message points to `the controls in`.

Before keys are sent, the window is brought to the front and checked to be there. If something else takes the front
(a message box, another program), nothing is typed and the step fails.
