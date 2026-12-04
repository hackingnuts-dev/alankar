# The signals pillar: what it is built on, and the terms that come with it

**Read on:** 4 December 2026 (UTC), from the exact files `alankar install signals` downloads. Their sizes and
SHA-256 values are pinned in `alankar/toolchain/signals.toml`.

Recording, frequencies and events use only Windows and Alankar's own code. Naming what is heard (`the birds in
clip`, `the sounds in clip`) uses the two things below.

## BirdNET+ V3.0: the sound model

- **What:** `BirdNET+_V3.0_Global_12K_FP16_pruned.onnx` (72,317,224 bytes), its labels file
  `BirdNET+_V3.0_Global_12K_Labels.csv`, `MODEL_LICENSE.txt` and `ACCEPTABLE_USE.txt`. They come from Zenodo
  record [24362980](https://zenodo.org/records/24362980), version 3.0.1 of 19 November 2026,
  DOI 10.5281/zenodo.24362980.
- **By:** The BirdNET Team, at the K. Lisa Yang Center for Conservation Bioacoustics (Cornell Lab of Ornithology)
  and Chemnitz University of Technology.
- **Licence:** `MODEL_LICENSE.txt` is the unmodified Apache License 2.0 text under a short header: "Apache License
  2.0 — Model Weights, Copyright (c) 2026 The BirdNET Team". The header says the licence covers the V3.0 audio
  models and the geomodel in every converted format, ONNX included. Zenodo's licence field says "Apache License
  2.0" too.
- **Acceptable use:** `ACCEPTABLE_USE.txt` is the team's policy. The licence header says it "is guidance and does
  not add conditions to this license". It asks users:
  - to follow the law and local recording rules;
  - to treat predictions as probabilities that can be wrong, and to check them before acting;
  - not to use BirdNET to harm wildlife, ecosystems or people. Its examples are poaching, locating sensitive
    species to harm them, weapons or military targeting, and **covert surveillance of people**.
  - not to name forks or derivative applications "BirdNET", "BirdNET+" or "BirdNET V3.0", or use the project's
    branding in a way that implies endorsement.
- **There is no TERMS_OF_USE file.** The record has no file by that name (all 18 of its files were listed). It is
  also no longer a developer preview: 3.0.1 is a release. The team's separate `birdnet-V3.0-dev` repository is code
  examples under the MIT licence, with its own copies of the two documents. `ACCEPTABLE_USE.md` is the same size
  as the Zenodo copy (2,986 bytes). `MODEL_LICENSE.md` has the same licence text, but its header is worded
  differently: it covers the weights "in all released formats ... including reduced-precision and pruned variants,
  the source checkpoint, and the label files". Zenodo's copy names only the weights. The labels file is part of
  the same Zenodo record, whose licence is Apache 2.0, so both copies agree that the labels may be used. Alankar
  keeps and passes on Zenodo's `MODEL_LICENSE.txt`, the copy that came with the files.
- **Not used:** the BirdNET+ geomodel (which species live where), as agreed. The labels file was used for names
  only.
- **Training data:** the model was trained on recordings from the Macaulay Library, iNaturalist, Xeno-canto, the
  Animal Sound Archive Berlin, Observation.org and non-public collections. The model licence doesn't cover those
  recordings, and none of them is downloaded or used.

### What this means for Alankar

Nothing in the licence restricts how Alankar can use the model. Apache 2.0 allows use, change and redistribution,
also in programs that are sold, on these conditions, which Alankar meets:

| Apache 2.0 asks | What Alankar does |
|---|---|
| Give recipients a copy of the licence (§4a) | `MODEL_LICENSE.txt` goes next to every program that uses the model, in `sound-model/` |
| Mark changed files (§4b) | The model is unchanged. `labels.txt` is made from the labels CSV, and `NOTICE.txt` says exactly how. |
| Keep copyright and attribution notices (§4c) | `MODEL_LICENSE.txt` is kept whole, and `NOTICE.txt` names the BirdNET Team and gives the citation |
| Pass on a NOTICE file if there is one (§4d) | The release has none |
| Don't use the licensor's trademarks (§6) | Alankar's sentences are `the birds in` and `the sounds in`, and the example is called Dawn Chorus. "Powered by BirdNET" is a credit, as the team asks. `NOTICE.txt` says the program is not made or endorsed by them. |

The acceptable-use guidance isn't a licence condition. Still, a program written in Alankar could break it, for
example by listening to people in secret. So:
- Alankar's AI rulebook tells the program writer to record only when the person running the program knows it is
  listening.
- The microphone is never on unless a program asks for a recording.

### Citation, as the team asks

> Lasseck, M., Eibl, M., Klinck, H., & Kahl, S. (2026). BirdNET+ V3.0 model files (Version 3.0.1). Zenodo.
> https://doi.org/10.5281/zenodo.24362980

## ONNX Runtime 1.32.0: what runs the model

- **What:** Microsoft's NuGet package `Microsoft.ML.OnnxRuntime` 1.32.0 (184,391,411 bytes). Only these files are
  unpacked from it:
  - `include/`;
  - the 64-bit Windows `onnxruntime.dll` and its import library;
  - `LICENSE` and `ThirdPartyNotices.txt`.

  Its GitHub repository answered 404 on the day, so NuGet, which publishes a SHA-512 for every package, was the
  source. The DLL carries a valid Authenticode signature from Microsoft Corporation.
- **Licence:** the MIT licence, "Copyright (c) Microsoft Corporation". Any program may use and distribute it, as
  long as the notice is kept. `ONNXRUNTIME-LICENSE.txt` and `ONNXRUNTIME-ThirdPartyNotices.txt` go next to every
  program that uses it, in `sound-model/`.

## Test sounds

No recording of a bird or a person is used in Alankar's tests. Free bird-sound collections were checked earlier:
- Xeno-canto gives each recording its own Creative Commons licence.
- ESC-50 is CC BY-NC.
- BirdNET 2.4's model is CC BY-NC-SA.

None of these was taken. The tests make their own sounds instead: tones, sweeps, noise and silence.
