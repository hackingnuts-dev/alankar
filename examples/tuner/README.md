# Tuner

The sound and music pillar's second milestone. Sing or play a note, and twice a second, for 30 seconds, it shows
which note it is, its hertz, and how far off it is. The meter's `o` moves 10 cents for each dot, and `|` is spot on.

```
alankar build tuner.alk
tuner                  asks first, then listens through the microphone
tuner "song.wav"       listens to a WAV file instead, half a second at a time (no microphone)
```

```
Tuner

Listening to song.wav, half a second at a time:
   A4   440.1 hertz   .....|.....   in tune
   C5   535.1 hertz   .....|...o.   sharp: a little lower
```

It records with `a raw recording`, the microphone's own sound: Windows' clean-up for voices takes a long, steady
note for noise and fades it out. A microphone that can't give its raw sound says so in a note, and the tuner still
listens.

It asks before using the microphone and does nothing unless the answer is yes. What it hears is kept only in memory,
long enough to work out the pitch, and is never saved to a file. The microphone is turned off at the end.
