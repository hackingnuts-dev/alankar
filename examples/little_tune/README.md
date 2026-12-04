# A Little Tune

The sound and music pillar's first milestone: an eight-bar tune written in Alankar. It has a melody on the flute,
chords on the piano and a drum rhythm. They are mixed, faded out at the end, played through the speakers and saved
as `a little tune.wav`. Nothing is downloaded and no sound file is read: every sample is made by the program.

```
alankar build little_tune.alk
little_tune
```

```
A Little Tune: 19.2 seconds, at 100 beats a minute.
The melody's notes, as heard:
  E4 G4 C5 B4 A4 G4 A4 B4 C5 E5 D5 E5 D5 C5 A4 G4 E4 G4 A4 G4 F4 D4 C4
Saved as 'a little tune.wav'. Playing it now...
Done.
```

The second line is the program listening to its own melody (`the notes in melody`), and it hears every note as
written. To change the tune, edit the notes in `melody` and the chords under them, or set `speed`.
