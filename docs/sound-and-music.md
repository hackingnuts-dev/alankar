# Sound and music: what Alankar puts on the computer

Everything in this pillar is Alankar's own C (`alankar/bridges/music/music.c`), using only the C library. It makes
notes, chords, tunes and rhythms by adding up sine waves (and, for the guitar, a plucked string worked out sample by
sample). It hears pitch with the YIN method, and tempo from how often the sound suddenly gets louder. Nothing is
downloaded: no sound fonts, no samples and no models. Nothing is redistributed, so there are no licences to record.

Sounds are the signals pillar's: 32,000 samples a second, one channel. So `plus` (mix), `joined with` (one after
the other), `times` (louder or quieter), `the part of`, and `save ... to "x.wav"` (16-bit mono WAV) all work on them.
`play clip` plays one through Windows' own sound, and waits until it ends.

## Making music

| Written | Makes |
| --- | --- |
| `a note "A4" for 2 beats` | one note; `for 0.5 seconds` also works. "A4" is 440 hertz, "C4" is middle C; `#` sharp, `b` flat; no octave means octave 4 |
| `a chord "C major" for 1 beat` | C, Cm / C minor, C7, Cmaj7, Cm7, Cdim, Cdim7, Caug, Csus2, Csus4, C6, Cm6, C9, C5; roots from C to F# in octave 4, G to B in octave 3 |
| `a tune "E4 G4 C5:2 \| - A4:1/2 [C major]:4"` | notes with spaces between them; `:` and beats (the usual is 1; `0.5`, `1/2`); `-` a rest; notes or a chord's name in `[ ]` played together; `\|` changes nothing |
| `a rhythm "k.h.s.h."` | each letter or dot is half a beat: `k` kick, `s` snare, `h` hi-hat, `c` clap, `x` the drum named; a capital is played harder; `.` or `-` a rest |

Each may end with `on the piano` (or organ, flute, guitar, bell, plain; a rhythm's `x`: drum, snare, hihat, clap)
and `at 100 beats a minute` (20 to 400; the usual is 120). A tune lasts exactly its beats. Each note rings a little
into the next, and the end is cut cleanly. A mix that would go past full scale is made quieter as a whole. The same
notes always make the same samples, on every computer.

`clip faded in over 1 second` and `clip faded out over 2 seconds` fade smoothly from or to silence.

## Hearing

- `the pitch of clip` is the note heard for most of the time anything is heard: `hertz`, `note` ("A4", or "" if
  half the sound or more has no clear pitch) and `cents` (how far from that note, in hundredths of a step; below 0
  is flat). Pitches from 55 to 1,600 hertz are heard (A1 to about G6).
- `the notes in clip` is a melody's notes: each has `note`, `hertz`, `start` and `length` (seconds). It is for one
  line of melody. A chord has no single note (C, E and G are heard as their common lowest, C2), and a note held or
  repeated without a gap is one note.
- `the tempo of clip` is beats a minute, from 40 to 240 (the nearer 120 when two fit as well). It is 0 when there is
  no steady beat or less than 2 seconds of sound.
- `the note of 440 hertz` is "A4". `the frequency of the note "A4"` is 440.

## The microphone

Recording is the signals pillar's. For music, record with `a raw recording of 0.5 seconds from the microphone`:
Windows cleans up what a microphone hears for voices (noise suppression, Voice Clarity, a microphone array's own
effects), and that clean-up takes a long, steady note for noise and fades it to silence. A raw recording asks
Windows for the microphone's own sound, as music. A microphone that can't give its raw sound still records (as
music) and the program shows a note saying so once. Plain `a recording of 0.5 seconds from the microphone` keeps
the clean-up, which helps speech. Switching from one to the other in a program turns the microphone off and on
again, so a little is missed in between.

Tried on a real laptop (4 December 2026; a Windows 11 laptop's built-in SoundWire microphone array): through plain
`a recording`, the tuner heard a sung note for about 2 seconds, then the clean-up faded it to near silence (-97
decibels) for the rest. Through `a raw recording` the microphone accepted raw mode (no note shown), the tuner heard
the sung note continuously for about 12 seconds (A#2, then C#3), and the room's own noise gave no false notes.

The tuner example asks the person before it listens, keeps what it hears only in memory while working out its
pitch, saves nothing, and turns the microphone off at the end (`stop listening`). Programs that record should do
the same: ask first, and keep a recording only if the person wants it.
