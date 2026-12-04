# Voice Notes

The speech and language pillar's milestone: a program, written in Alankar, that records a spoken note, writes down
what was said, and reads it back.

```
alankar install speech            (once: whisper.cpp, Whisper and Opus-MT; it says how big and asks first)
alankar build voice_notes.alk
voice_notes                       records each note from the microphone
voice_notes note.wav              hears that recording instead (as the tests do)
```

Then type what to do, with or without small mistakes ("reed my notes" works), or press Enter and say it:

| Command | What it does |
|---|---|
| record a note | counts down ("Listening in 3... 2... 1..."), listens for 8 seconds with a bar showing how loud each half second is, writes down what was said, saves the recording, and reads the words back |
| read my notes | reads every note aloud, numbered |
| read the last note | reads the newest note aloud |
| play the last recording | plays the newest recording as it was made |
| translate the last note | shows the newest note in Hindi (or, if it was said in Hindi, in English) |
| delete my notes | deletes every note and recording |
| quit | ends the program |

It shows the name of the microphone it records with when it starts.

Notes can be in English or Hindi, and only those: spoken Hindi and Urdu sound almost the same, so when Whisper
guesses Urdu the note is heard again as Hindi. It writes Hindi in Devanagari, and reads each note
back in its own language. Reading Hindi aloud needs a Hindi Windows voice (Settings: Time & language, Speech, Add
voices, Hindi (India)); without one, the program says how to add it.

Everything stays on this computer, in the folder `voice notes` beside the program: `notes.txt` has one note a line,
and `note 1.wav`, `note 2.wav`, ... are the recordings. The microphone is on only while it says it is listening.

What it hears is Whisper's best guess, and the translation is Opus-MT's: check them. With
`ALANKAR_SPEECH_SILENT=1` it reads nothing aloud and plays nothing (the tests use this).

It shows the pillar's sentences:

```
clip is a recording of seconds seconds from the microphone       (the signals pillar)
heard is clip turned into text                                   (English or Hindi, whichever it sounds more like;
                                                                  'turned into Hindi text' names the language)
read heard aloud                                                 (in the note's own language)
wanted is the command in typed out of commands                   (allowing for small differences)
show last translated into Hindi
play a sound from latest
```
