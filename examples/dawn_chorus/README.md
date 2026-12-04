# Dawn Chorus: a bird-call identifier written in Alankar

**Powered by BirdNET.** Dawn Chorus names the birds it hears with BirdNET+ V3.0, a trained model made by The
BirdNET Team (K. Lisa Yang Center for Conservation Bioacoustics, Cornell Lab of Ornithology, and Chemnitz University
of Technology). The model is licensed under the Apache License 2.0. Dawn Chorus is not made or endorsed by the
BirdNET team.

It needs the sound model, once:

    alankar install signals

Then, from Alankar's own folder with its `.venv` activated:

    alankar build examples/dawn_chorus/dawn_chorus.alk
    dawn_chorus garden.wav          the birds in a recording (a WAV file)
    dawn_chorus garden.wav 20       also those it is only 20% sure of (the usual is 50%)
    dawn_chorus                     listens to the microphone for a minute, 3 seconds at a time

It writes each bird with the time it was heard, its scientific name and how likely it is, then how often each
kind was heard:

    Dawn Chorus: which birds are singing?
    Powered by BirdNET (BirdNET+ V3.0, by The BirdNET Team, Apache License 2.0)

    The birds in cuckoo.wav:
      0:00  Common Cuckoo (Cuculus canorus), 13% likely
      0:03  Common Cuckoo (Cuculus canorus), 13% likely

    Heard 1 kind of bird:
      Common Cuckoo, 2 times

(That is a cuckoo made up by the tests, `tests/test_signals_identify.py`: two plain tones a second, 630 and 542
hertz. A real cuckoo is named with far more confidence.) When it hears something but can't name a bird, it says
so rather than guessing.

## How it works

It is about 70 lines. The work is done by four of the signals pillar's values:
- `a sound from file` reads the recording;
- `a recording of 3 seconds from the microphone` listens. Each recording carries on where the last stopped, so
  nothing is missed between them;
- `the birds in clip with at least least percent confidence` names the birds, 3 seconds at a time;
- `the events in clip` tells "something was heard" from silence.

`stop listening` turns the microphone off when it is done.

## Please

- Its names are likelihoods, not facts. Check a rare bird before you report it.
- Listen only where people know you are listening. The BirdNET team asks that their model is never used for
  covert surveillance of people, or to find wildlife to harm it. See `sound-model/ACCEPTABLE_USE.txt`, which
  building the program puts next to it.
- Copy the folder `sound-model` and `onnxruntime.dll` with the program. They hold the model, its licence and the
  credit.
