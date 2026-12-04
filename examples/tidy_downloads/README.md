# Tidy Downloads

The automation pillar's milestone: a program, written in Alankar, that sorts a Downloads-style folder into folders by
file type (Pictures, Documents, Music, Videos, Archives, Programs, Other). It shows every change first, changes
nothing unless the person types yes, and can put everything back.

```
alankar build make_test_folder.alk
alankar build tidy_downloads.alk
make_test_folder                  makes "Downloads test", 23 pretend files to try it on
tidy_downloads                    shows the plan, asks, and tidies "Downloads test"
tidy_downloads undo               shows what undoing would do, asks, and puts everything back
tidy_downloads "C:\Users\me\Downloads"        another folder (and: tidy_downloads undo "C:\Users\me\Downloads")
```

Nothing is downloaded and no administrator is needed. The plan is written with `plan these changes, keeping the undo
in undo:`: each `move the file` inside it only adds to the plan. Then:

- A file going where one of the same name already is gets its own name, such as `photo (2).jpg`. Nothing is ever
  overwritten.
- Files still downloading (`.crdownload`, `.part`, `.tmp`) and folders stay where they are.
- What was done is kept next to the folder as `Downloads test.undo`. `tidy_downloads undo` reads it, puts each file
  back, removes the folders it made if they are empty, and deletes the undo file.

A session (yes was typed after the question):

```
Tidy Downloads

29 changes would be made, in C:\try:
    1. Make the folder "Downloads test\Videos"
    2. Move "Downloads test\birthday video.mp4" to "Downloads test\Videos\birthday video.mp4"
    3. Make the folder "Downloads test\Documents"
    4. Move "Downloads test\budget 2027.xlsx" to "Downloads test\Documents\budget 2027.xlsx"
    ...
   29. Move "Downloads test\voice memo.m4a" to "Downloads test\Music\voice memo.m4a"
Nothing has been changed yet. If they are made, what was done is kept in "Downloads test.undo", so they can be undone.
Go ahead? Type yes to make these changes (anything else changes nothing): yes
Made 29 changes. To put everything back: undo the changes in "Downloads test.undo".
1 file(s) still downloading were left where they are.
```
