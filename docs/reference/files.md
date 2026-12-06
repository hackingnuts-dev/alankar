---
title: "Reference: Files and folders"
order: 9
description: "Reading and writing files, and tidying folders"
generated: true
---

# Files and folders

Reading and writing files, and tidying folders.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [write](#write), [read](#read), [folders](#folders), [planning](#planning), [relocating](#relocating), [undoing](#undoing).

## write

Saves a value in a file, as a line of text. "write" replaces what the file held; "add ... to the end of the file" keeps it and adds a line. If the file can't be written, that is a failure (see "try to").

Examples:

```alankar fragment
write total to the file result.txt
add "Ravi" to the end of the file names.txt
```

Every way to write it (the first is the usual one):

- `write {value} to the file {file}`
- `add {value} to the end of the file {file}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.

## read

Reads the text in a file and gives it a name ("and call it ..."; without that, the text is called contents). If the file can't be read, that is a failure (see "try to").

Examples:

```alankar fragment
read the file notes.txt and call it notes
read the file notes.txt
```

Every way to write it (the first is the usual one):

- `read the file {file} and call it {name}`
- `read the file {file}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{name}` is one name.

## folders

Makes a new folder (nothing changes if it is there already), deletes a file, or copies one. "delete the file" puts it in the Recycle Bin, so it can be restored from there; only "delete the file ... permanently" removes it for good. A copy never replaces a file already there (that is a failure) unless the sentence ends ", replacing it"; the folder it goes in must be there. If it can't be done (the file doesn't exist, the folder can't be made), that is a failure (see "try to"). "this folder" is the list of files in the folder the program runs in; 'the folder "data"' lists another; 'the file notes.txt exists' says whether there is one.

Examples:

```alankar fragment
make the folder "reports"
delete the file old.txt
delete the file "cache.tmp" permanently
copy the file "holiday.jpg" to "sorted/holiday.jpg"
copy the file "settings.ini" to "backup/settings.ini", replacing it
```

Every way to write it (the first is the usual one):

- `make the folder {file}`
- `delete the file {file} permanently`
- `delete the file {file}`
- `copy the file {file} to {file}, replacing it`
- `copy the file {file} to {file}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one.

## planning

Changes to files, planned first (the automation pillar). The file sentences in its steps (move, rename, copy, delete, make the folder) change nothing at first: each is added to a plan. At the end the whole plan is shown, and the person is asked; only if they type yes is it carried out. Nothing is ever overwritten: a file going where one is already gets a name of its own, "photo (2).jpg", and the plan says so. What was done is kept in an undo file ("changes.undo", or ", keeping the undo in ..."), and "undo the changes in" it puts everything back. Deleted files go to the Recycle Bin. Writing files isn't done inside a plan.

Examples:

```alankar fragment
plan these changes:
plan these changes, keeping the undo in "tidy.undo":
```

Every way to write it (the first is the usual one):

- `plan these changes, keeping the undo in {file}:`
- `plan these changes:`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one.

## relocating

Inside "plan these changes:" only: moves a file into another folder (one whose name ends with /, or that is or will be a folder: it keeps its name; a folder that isn't there is made first), or to a new path; or gives it a new name in the same folder.

Examples:

```alankar fragment
move the file "holiday.jpg" to "Pictures/"
rename the file "IMG_0001.jpg" to "Holiday 1.jpg"
```

Every way to write it (the first is the usual one):

- `move the file {file} to {file}`
- `rename the file {file} to {value}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.

## undoing

Puts back the changes a plan made: shows what undoing would do, asks, and does it only if the person types yes. A file deleted by the plan is in the Recycle Bin: it is restored from there by the person.

Examples:

```alankar fragment
undo the changes in "changes.undo"
```

Every way to write it (the first is the usual one):

- `undo the changes in {file}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one.
