---
title: "Reference: Sound, music, video and speech"
order: 15
description: "Playing sounds and videos, and speaking aloud"
generated: true
---

# Sound, music, video and speech

Playing sounds and videos, and speaking aloud.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [play](#play), [sound](#sound), [pausing](#pausing), [going](#going), [saving](#saving), [speaking](#speaking), [listening](#listening).

## play

Plays a sound effect once ("play the sound"), from the start even if it is still playing, or music ("play the music"), over and over until "stop the music" or other music. Sounds are WAV, OGG, MP3 or FLAC files, played by raylib; any other kind (M4A, AAC, Opus, WMA, the sound of a video) is played through FFmpeg ("alankar install media"). A sound or music file that isn't there is a warning, not a mistake: the game says so once and goes on without it ("alankar assets" lists the built-in sounds and pictures, and "alankar assets missing game.alk" makes placeholders for the missing ones). "play clip" plays a video made with "a video from" (from where it is; from the start once it has ended), shown with "draw clip" under "every frame:"; "play the video" with a file plays all of it, in the game window or a window of its own, before the program goes on (Space pauses, the arrow keys go back or forward 5 seconds, Escape ends it).

Examples:

```alankar fragment
play the sound "coin.wav"
play the music "theme.ogg"
play clip
play the video "intro.mp4"
```

Every way to write it (the first is the usual one):

- `play the sound {value}`
- `play the music {value}`
- `play the video {value}`
- `play {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## sound

"stop the music" stops it; "set the volume to ... percent" sets how loud every sound and the music are, from 0 (silent) to 100 (as loud as they are).

Examples:

```alankar fragment
stop the music
set the volume to 50 percent
```

Every way to write it (the first is the usual one):

- `stop the music`
- `set the volume to {value} percent`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## pausing

Pauses a video made with "a video from": its picture stays, its sound stops, and its position stays where it is until "play" goes on from there.

Examples:

```alankar fragment
pause clip
```

Every way to write it (the first is the usual one):

- `pause {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## going

Moves a video made with "a video from" to another time: forward or back by some seconds from where it is, or to a time from its start. It shows the picture at that time straight away, and goes on playing if it was playing.

Examples:

```alankar fragment
go forward 5 seconds in clip
go back 10 seconds in clip
go to 30 seconds in clip
```

Every way to write it (the first is the usual one):

- `go forward {value} seconds in {value}`
- `go back {value} seconds in {value}`
- `go to {value} seconds in {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## saving

Saves the picture a video shows at a time ("the frame at 2 seconds") as a picture file (PNG, BMP, TGA or JPG, by its name), or all its sound as a WAV file (48,000 samples a second, two channels). The video stays where it was. No game window is needed.

Examples:

```alankar fragment
save the frame at 2 seconds of clip to "frame.png"
save the sound of clip to "sound.wav"
```

Every way to write it (the first is the usual one):

- `save the frame at {value} seconds of {value} to {value}`
- `save the sound of {value} to {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## speaking

"read ... aloud" reads text aloud through the speakers with one of Windows' own voices, and waits until it has been said (the speech and language pillar). Text written in Devanagari is read in Hindi, anything else in English; "in Hindi" or "in English" says which. Hindi needs a Hindi voice, which Windows adds in Settings (Time & language, Speech, Add voices); without one the program says how to add it.

Examples:

```alankar fragment
read "Your notes are saved." aloud
read note aloud in Hindi
```

Every way to write it (the first is the usual one):

- `read {value} aloud in hindi`
- `read {value} aloud in english`
- `read {value} aloud`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## listening

Turns the microphone off (the signals pillar). It is turned on by the first "a recording of ... seconds from the microphone", and stays on until this or the end of the program, so each recording carries on where the last stopped and nothing is missed between them. The next recording turns it on again.

Examples:

```alankar fragment
stop listening
```

Every way to write it (the first is the usual one):

- `stop listening`
