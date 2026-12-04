# The healthcare pillar: heart signals

**Educational tool, not a medical device.** These programs are for learning how heart signals are read; what they
find is an estimate, never a diagnosis.

| Program | What it does |
| --- | --- |
| `ecg_viewer.alk` | Milestone 1: reads a recorded heart signal, measures its heart rate, finds the beats that look irregular, compares them with the beats the recording's cardiologists marked, saves a picture of the first minute and plays the trace live in a window |

Run it from this folder (the window needs `alankar install games`):

    cd examples/heart
    alankar run ecg_viewer.alk            (record 119: frequent early, wide beats)
    alankar run ecg_viewer.alk 100        (record 100: a mostly regular rhythm)

In the window: Space pauses, Left and Right go five seconds back or on, Escape closes it.

For record 119 it shows:

    Educational tool, not a medical device.
    Record 119 of the MIT-BIH Arrhythmia Database: 30.1 minutes of lead MLII.
    Heart rate: 66.5 beats a minute, from 1988 beats.
    451 beats look irregular. The first five:
      at 1.4 seconds: early, an unusual shape and wide (211 ms wide)
      ...
    The recording's cardiologists marked 1987 beats, 444 of them not normal.

## The data

`mitdb/` holds records 100 and 119 of the MIT-BIH Arrhythmia Database (PhysioNet), under the Open Data Commons
Attribution License v1.0: see `mitdb/NOTICE.txt` and `mitdb/LICENSE-ODC-By-1.0.txt`. When a program here is built,
the notice and licence go beside it, in `data-notices/mitdb/`. Their SHA-256 values are in `mitdb/SHA256SUMS`, and
everything about them is in `docs/healthcare-licences.md`.
