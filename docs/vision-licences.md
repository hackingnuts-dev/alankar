# The images and vision pillar: what it is built on, and the terms that come with it

**Read on:** 4 December 2026 (UTC), from the exact files `alankar install vision` downloads. Their sizes, SHA-256
values and the fixed commit each comes from are pinned in `alankar/toolchain/vision.toml`.

Opening, resizing, cropping, rotating, filtering and saving pictures use only stb_image, stb_image_resize2 and
stb_image_write (by Sean Barrett and others; public domain or MIT, as each file says). They come with raylib's
source (`alankar install games`), are compiled into the program, and need no notice. Finding faces, things and
text uses the four models and the runtime below.

## The one firm rule: faces are found, never recognised

`the faces in photo` gives where each face is (x, y, width, height) and how sure the model is that it *is* a face.
That is all. Alankar has no sentence that recognises who a person is, compares one face with another, or tells
anything about a person from their face (age, sex, mood, ethnicity). It never will.
- YuNet only finds faces. It cannot recognise anyone, and no face-recognition model is downloaded.
- A face record has five fields, and `tests/test_vision.py` checks that it keeps only those, and that no operation's
  words say "who", "recognise" or "identify".
- The AI rulebook (`alankar/ai/writer.py`) tells the program writer the same thing, so a program written for
  someone doesn't try to build it either.

`photo with the faces blurred` is there to protect people's privacy when a picture is shared.

## The models

All four are from the OpenCV Zoo ([github.com/opencv/opencv_zoo](https://github.com/opencv/opencv_zoo)), as
published on Hugging Face under `huggingface.co/opencv`. Each is downloaded from a fixed commit, with its
repository's `LICENSE`, and used unchanged.

| What it does | Model | Repository @ commit | File (bytes) | `--small` file (bytes) | Licence |
|---|---|---|---|---|---|
| Faces | YuNet, 2023mar | `opencv/face_detection_yunet` @ `3cc26e7f` | `face_detection_yunet_2023mar.onnx` (232,589) | `..._int8.onnx` (100,416) | MIT, Copyright (c) 2020 Shiqi Yu |
| Things | YOLOX-S, 2022nov | `opencv/object_detection_yolox` @ `78c368f7` | `object_detection_yolox_2022nov.onnx` (35,858,002) | `..._int8.onnx` (9,079,452) | Apache License 2.0, Copyright (c) 2021-2022 Megvii Inc. |
| Where text is | PP-OCRv3 detector (English), 2023may | `opencv/text_detection_ppocr` @ `c299e81a` | `text_detection_en_ppocrv3_2023may.onnx` (2,423,490) | `..._int8.onnx` (705,007) | Apache License 2.0, Copyright (c) 2016 PaddlePaddle Authors |
| Reading it | CRNN | `opencv/text_recognition_crnn` @ `6487ac54` | `text_recognition_CRNN_CH_2023feb_fp16.onnx` (32,472,394) | `text_recognition_CRNN_CH_2022oct_int8.onnx` (25,783,320) | Apache License 2.0 (the plain text, no owner filled in) |

In all: 70,986,475 bytes (67.7 MiB), or 35,668,195 bytes (34 MiB) with `--small`. The int8 models are smaller and
quicker, and slightly less accurate.

They are kept in `~/.alankar/cache` (as downloaded) and `~/.alankar/vision` (named `faces.onnx`, `things.onnx`,
`text.onnx`, `reading.onnx`, each with its `-LICENSE.txt`, plus `characters.txt` and `NOTICE.txt`). They are never in
the project.

The models are run on the processor by **ONNX Runtime 1.32.0**, the same copy the signals pillar uses: MIT licence,
Copyright (c) Microsoft Corporation (see `docs/signals-licences.md`).

`characters.txt` is the 94 characters the CRNN reads (digits, upper and lower case letters and 32 punctuation
marks), in the order of its scores. The list is in `vision.toml`, as the zoo's own code
gives it (`CHARSET_CH_94` in `text_recognition_crnn`, Apache 2.0): it says what each of the model's scores means.

## The training data: a caveat

The models' licences allow any use, including in programs that are sold. The data they were trained on has
stricter terms, which don't pass to the models but are worth knowing:
- **YuNet** was trained on **WIDER FACE**, a research dataset of pictures from the web, offered for
  non-commercial research.
- **YOLOX-S** was trained on **COCO**. Its annotations are CC BY 4.0, and its pictures come from Flickr under each
  photographer's own licence.
- **PP-OCRv3** and the **CRNN** were trained by their makers on public and synthetic text datasets.

None of these datasets is downloaded, kept or passed on by Alankar. The OpenCV Zoo publishes the models under the
licences above. Whether a dataset's terms reach a model trained on it isn't settled law. Anyone who ships a
product built on these models, especially one about faces, should check that for themselves.

## What goes with a program

A program that finds faces, things or text gets, next to it:
- `onnxruntime.dll`;
- a `vision-models` folder holding the four models and their four licence files, `characters.txt`, `NOTICE.txt`
  (what each model is, its licence, the training-data caveat and the never-recognise rule), and ONNX Runtime's
  `LICENSE` and `ThirdPartyNotices.txt`.

These are hard links where the disk allows. A program that only opens, changes and saves pictures needs none of
them.

| The licences ask | What Alankar does |
|---|---|
| MIT: keep the copyright notice and licence with copies | `faces-LICENSE.txt` and `ONNXRUNTIME-LICENSE.txt` go with every program that uses them |
| Apache 2.0 §4a: give recipients a copy of the licence | `things-`, `text-` and `reading-LICENSE.txt` go with every program that uses them |
| Apache 2.0 §4b: mark changed files | The models are unchanged; only their file names are shorter, and `NOTICE.txt` gives each one's original name |
| Apache 2.0 §4c: keep attribution notices | Each licence file is kept whole, and `NOTICE.txt` names the authors |
| Apache 2.0 §4d: pass on a NOTICE file | None of the four repositories has one (their files were listed on 4 December 2026) |
| Apache 2.0 §6: don't use trademarks | The sentences are `the faces in`, `the things in` and `the text in`, and nothing is named after the models |

## The test photos

`examples/photos` has four public-domain photos (NASA, FEMA and the EPA's Documerica) and a sign drawn for the tests.
`examples/photos/SOURCES.md` gives each photo's source page and credit.
