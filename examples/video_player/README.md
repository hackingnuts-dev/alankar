# A simple video player, written in Alankar

`player.alk` plays `video.mp4`, kept next to it, in a 960 by 600 window: the video as big as fits, with its sound,
and a bar below it showing how far it has played.

- Space plays and pauses it (once it has ended, Space plays it again from the start).
- The left and right arrows go back and forward 5 seconds.
- Clicking the bar goes to that time.
- M turns the sound off and on.
- Escape closes it.

Any video FFmpeg can read works: MP4, MKV, WebM, MOV, AVI, in H.264, H.265, VP9, AV1 and many more. Rename it
`video.mp4` (the name only; the file isn't changed), or change the name in the program.

To try it:

    alankar install games      (raylib: the window, the drawing and the sound card)
    alankar install media      (FFmpeg: reading and decoding the video and its sound)
    alankar run player.alk

FFmpeg's DLLs (the LGPL build, as shared libraries) are put next to the program when it is built.

The `video.mp4` here is FFmpeg's test picture with a 440 Hz tone, 8 seconds long. `tests/test_media.py` plays it
hidden, pressing Space, the arrows and M and clicking the bar, and checks what is drawn. `alankar bench --media`
times a player like this one, with a full HD video, against the same player in C++ (`bench/video_player.cpp`).
