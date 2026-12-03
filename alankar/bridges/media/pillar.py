"""The media pillar's sentences and values: video and sound through FFmpeg, shown and played in a game window.

    clip is a video from "trailer.mp4"
    play clip                                  pause clip
    go forward 5 seconds in clip               go back 5 seconds in clip        go to 30 seconds in clip
    every frame:
        draw clip                              (as big as fits in the window; or 'draw clip at 0, 0, 640 by 360')
    show clip's position                       (its length, width, height, frame rate, has sound, playing,
                                                ended)
    play the video "intro.mp4"                 (the whole video, then the program goes on)
    save the frame at 2 seconds of clip to "frame.png"
    save the sound of clip to "sound.wav"
    play the sound "voice.m4a"                 (a sound or music in a format raylib can't read: through FFmpeg)

Its operations are the games pillar's (alankar/bridges/games/pillar.py: OPERATIONS, where these are added), so the
checker, translator and runtime treat them the same way; their C functions are in media_bridge.c.
"""

from __future__ import annotations

from ...kinds import Kind, RecordKind

# A video: a record of the program's, 8 bytes a field, in this order (media_bridge.c: VideoRecord). The bridge fills
# it in, and keeps its position, playing and ended up to date.
VIDEO_FIELDS = (
    ("file", Kind.TEXT),
    ("width", Kind.WHOLE), ("height", Kind.WHOLE),            # its pictures' size, in pixels
    ("length", Kind.DECIMAL),                                  # in seconds
    ("frame rate", Kind.DECIMAL),                              # pictures a second
    ("has sound", Kind.YES_NO),
    ("position", Kind.DECIMAL),                                # how far it has played, in seconds
    ("playing", Kind.YES_NO), ("ended", Kind.YES_NO),
    ("number", Kind.WHOLE),                                    # which of the bridge's players it is
)
VIDEO = RecordKind("video", VIDEO_FIELDS)

FIT = -2         # 'draw clip' alone: as big as fits in the window, in the middle
NATURAL = -1     # 'draw clip at 10, 10': as big as the video is
TO, FORWARD, BACK = 0, 1, -1   # 'go to ... seconds in', 'go forward', 'go back'

# The sound files raylib reads itself; others (M4A, AAC, Opus, WMA, the sound of a video, ...) go through FFmpeg.
RAYLIB_SOUNDS = (".wav", ".ogg", ".mp3", ".flac", ".qoa", ".xm", ".mod")


def operations():
    """The media pillar's operations, added to the games pillar's table (pillar.Operation)."""
    from ..games.pillar import NUMBER, Operation
    return {
        "video": Operation("video", (Kind.TEXT,), VIDEO, "a video from"),
        "play video": Operation("play_video", (VIDEO,), None, "play"),
        "pause video": Operation("pause_video", (VIDEO,), None, "pause"),
        "seek video": Operation("seek_video", (VIDEO, NUMBER, Kind.WHOLE), None, "go to ... seconds in"),
        "draw video": Operation("draw_video", (VIDEO, NUMBER, NUMBER, NUMBER, NUMBER), None, "draw"),
        "play video file": Operation("play_video_file", (Kind.TEXT,), None, "play the video"),
        "save frame": Operation("save_frame", (VIDEO, NUMBER, Kind.TEXT), None, "save the frame at"),
        "save sound": Operation("save_sound", (VIDEO, Kind.TEXT), None, "save the sound of"),
        "media sound": Operation("media_sound", (Kind.TEXT,), None, "play the sound"),
        "media music": Operation("media_music", (Kind.TEXT,), None, "play the music"),
    }


MEDIA_OPS = frozenset(("video", "play video", "pause video", "seek video", "draw video", "play video file",
                       "save frame", "save sound", "media sound", "media music"))


def uses_media(sentences) -> bool:
    from ..games.pillar import game_nodes
    from ...reader.tree import GameStep, GameValue
    return any(isinstance(node, (GameStep, GameValue)) and node.op in MEDIA_OPS for node in game_nodes(sentences))
