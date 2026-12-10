# The speech and language pillar: what it is built on, and the terms that come with it

**Read on:** 4 December 2026 (UTC), from the exact files `alankar install speech` downloads. Their sizes, SHA-256
values and the fixed commit or tag each comes from are pinned in `alankar/toolchain/speech.toml`. Everything runs on
this computer: no cloud account is needed, except for `translated into ... by the AI`, which a program has to ask for
in so many words.

| What it does | Built on | Licence | Commercial use |
|---|---|---|---|
| Hearing speech | whisper.cpp 1.9.6 (code), OpenAI's Whisper (model) | MIT, MIT | Yes |
| Telling speech from silence and noise | Silero VAD v6.2.0, as whisper.cpp's ggml file | MIT | Yes |
| Using the graphics card | the LunarG Vulkan SDK, only to build whisper.cpp | MIT / Apache 2.0 components; nothing ships | Yes |
| Translating English and Hindi | Opus-MT (Helsinki-NLP), as ONNX files converted by Xenova | Apache License 2.0 | Yes |
| Running the translators | ONNX Runtime 1.32.0 (from the signals pillar) | MIT | Yes |
| Reading aloud | Windows' own voices, through SAPI | part of Windows | Yes (see below) |
| Understanding commands | Alankar's own code | Alankar's | Yes |

Nothing licensed under the AGPL, the GPL, or for non-commercial or research use only is downloaded or used.

## Hearing: whisper.cpp and Whisper

**whisper.cpp** ([github.com/ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp)), tag `v1.9.6` (tag
object `00c1630c14fc8fc187aa4c5ae3975d81ac2e6517`), downloaded as GitHub's source archive
`whisper.cpp-1.9.6.zip` (11,215,956 bytes, SHA-256 `b30a7eb5...64745011`). MIT licence, "Copyright (c) 2023-2026
The ggml authors" (its `LICENSE`, SHA-256 `94f29bbe...0f1d010d`). The Windows release comes with it built (with
Vulkan), so `alankar install speech` downloads only the models; from Alankar's source, it builds it on this
computer with Microsoft's compiler, CMake and Ninja (from Visual Studio's Build Tools): as DLLs, with a backend for
each generation of x86 processor (the best one is chosen when a program starts) and, when the Vulkan SDK is
installed, one for graphics cards. A program that hears speech carries `whisper.dll`, ggml's DLLs and Microsoft's C++
runtime DLLs (which Microsoft allows to be copied with a program), and `speech-models/WHISPER-CPP-LICENSE.txt`.

**Whisper** (OpenAI; [github.com/openai/whisper](https://github.com/openai/whisper)), MIT licence, "Copyright (c)
2022 OpenAI" (its `LICENSE` at commit `86098128`, 1,063 bytes, SHA-256 `b5d65a59...97e35e9d`, is downloaded and put
beside every program that hears, as `speech-models/WHISPER-LICENSE.txt`). The models are whisper.cpp's conversions,
from `huggingface.co/ggerganov/whisper.cpp` at commit `5359861c739e955e79d9a303bcbc70fb988958b1` (that repository
is MIT too):

| Install | File | Bytes | SHA-256 |
|---|---|---|---|
| `alankar install speech` | `ggml-large-v3-turbo-q5_0.bin` (large-v3-turbo, 5-bit) | 574,041,195 | `394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2` |
| `--small` | `ggml-small.bin` (small) | 487,601,967 | `1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b` |
| both | `ggml-silero-v6.2.0.bin` (Silero VAD) | 885,098 | `2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987` |

large-v3-turbo was chosen because Hindi matters most: the small model is quicker on a slow computer, but noticeably
weaker at Hindi, and `alankar install speech --small` says so before it downloads anything.

Whisper was trained by OpenAI on 680,000 hours of audio collected from the web; that data isn't distributed with the
model or with any program. What it writes down is a best guess, and can be wrong, especially with names, noise or
mixed languages. Given a recording with nobody speaking, Whisper tends to make words up ("Thank you.", "Hmm."), so
Alankar treats a recording whose loudest tenth of a second is quieter than -50 decibels as silence, and leaves out
any piece Whisper itself thinks is more likely not speech. Loud sounds that aren't speech (a steady tone, loud
noise) got past both of those, so `alankar install speech` gets Silero VAD v6.2.0 too: `ggml-silero-v6.2.0.bin` from `huggingface.co/ggml-org/whisper-vad`
at commit `9ffd54a1e1ee413ddf265af9913beaf518d1639b` (885,098 bytes, SHA-256 `2aa269b7...c6c9f7fb6987`; the
repository's licence is MIT), with Silero's own `LICENSE` from `github.com/snakers4/silero-vad` at tag `v6.2`
(1,075 bytes, SHA-256 `2e63e9a3...e925520b`): MIT, "Copyright (c) 2020-present Silero Team". It finds where someone
is speaking, and only those parts are heard; it goes beside every program that hears, as `speech-models/vad.bin`
with `VAD-LICENSE.txt`. With it, silence, noise and a steady tone are all heard as nothing.

Spoken Hindi and Urdu sound almost the same, and Whisper sometimes guesses Urdu for Hindi and writes it in Urdu's
script. Alankar's sentences hear English or Hindi only: when the language isn't named, Urdu's likelihood counts as
Hindi's, and words that still come out in Urdu's script are heard again as Hindi, so Hindi is always written in
Devanagari. A program can also name the language: `clip turned into Hindi text`.

## The graphics card: the Vulkan SDK

The LunarG Vulkan SDK 1.4.363.1 (`vulkansdk-windows-X64-1.4.363.1.exe`, 303,066,832 bytes, SHA-256
`c02932bd...23dd0a6a`, from `sdk.lunarg.com`) is installed by the person, with an administrator's permission:
Alankar never installs it. Its `Licenses/LICENSE.txt` says it is made of "100% open-source components", most "MIT or
Apache 2.0", and that "the SDK itself is not licensed". It is used only to build whisper.cpp's Vulkan backend
(`glslc` compiles its shaders). Nothing from the SDK goes with a program: the `vulkan-1.dll` a program uses comes
with the graphics card's driver.

Without the SDK, or on a computer with no graphics card Vulkan can use, speech is heard on the processor, and the
first time a program hears something it says so in plain English. An integrated graphics chip is passed over (the
processor is about as quick, and Vulkan's first run on it is slow). `ALANKAR_SPEECH_DEVICE=processor` makes a
program use the processor.

On this laptop (Intel Core Ultra 9 275HX, NVIDIA GeForce RTX 5090 Laptop GPU), hearing whisper.cpp's 11 second
sample took 182 ms on the graphics card and 4.8 s on the processor: about 26 times as fast
(`bench/RESULTS_SPEECH.md`).
The first time a program uses the card, Vulkan compiles its shaders, which takes a few seconds once.

## Translating: Opus-MT

The translators are Opus-MT models by Helsinki-NLP (the Language Technology Research Group at the University of
Helsinki; Jörg Tiedemann and others), trained on the OPUS collection of openly published parallel texts:

| Direction | Original model @ commit | Its model card (bytes, SHA-256) | Licence |
|---|---|---|---|
| English to Hindi | `Helsinki-NLP/opus-mt-en-hi` @ `75d7f7c9232b2891c7d65fe4ef635616c72be867` | `README.md` (2,137, `53d8ba92...18447175`) | Apache License 2.0 (`license: apache-2.0`) |
| Hindi to English | `Helsinki-NLP/opus-mt-hi-en` @ `a7d96a16729f812578bd55e7366147beda625d86` | `README.md` (901, `57f1b83c...5838`) | Apache License 2.0 (`license: apache-2.0`) |

### Where the ONNX files come from

Helsinki-NLP publishes these models for PyTorch and TensorFlow. The files Alankar downloads are ONNX conversions of
them, made by **Xenova** (Joshua Lochner, of Hugging Face) for Transformers.js. They are the same weights in another
format, published without a licence of their own, so the original's Apache License 2.0 applies. Each file is pinned
to a commit of Xenova's repository, and each model card is downloaded from Helsinki-NLP's own repository and put
beside every program that translates (`speech-models/english-hindi/README.md`, with the licence's text in
`LICENSE.txt`).

| File | `Xenova/opus-mt-en-hi` @ `7aad7200` (bytes) | `Xenova/opus-mt-hi-en` @ `99853100` (bytes) |
|---|---|---|
| `onnx/encoder_model.onnx` | 203,689,772 | 202,004,268 |
| `onnx/decoder_model_merged.onnx` | 229,578,584 | 227,889,788 |
| `tokenizer.json` | 6,679,560 | 6,578,153 |
| `config.json` | 1,389 | 1,376 |
| `--small`: `onnx/encoder_model_quantized.onnx` | 51,337,630 | 50,916,254 |
| `--small`: `onnx/decoder_model_merged_quantized.onnx` | 58,638,488 | 58,213,820 |

(Each file's SHA-256 is in `alankar/toolchain/speech.toml`.) The `--small` files are the same models quantised to 8
bits by Xenova: about a quarter of the size, slightly less accurate.

Because they are someone else's conversions, they were checked before being relied on: test sentences were
translated with them both ways, first by a small Python program and then by Alankar's own C, which gives the same
answers (`tests/test_speech.py` checks some of them on every run). They translate sensibly both ways:

| Asked | Translated |
|---|---|
| The weather is very nice today. | मौसम आज बहुत अच्छा है. |
| I will meet you at the station tomorrow morning. | मैं कल सुबह स्टेशन में आप मिलेंगे. |
| Please call me when you reach home. | कृपया मुझे फोन जब तुम घर पहुंच जाओ. |
| Where is the nearest hospital? | सबसे नज़दीकी अस्पताल कहां है? |
| The children are playing in the garden. | बच्चे बगीचे में खेल रहे हैं. |
| आप कैसे हैं? | How are you? |
| मुझे दूध खरीदने की याद दिलाना। | Remind me of buying milk. |
| मैं कल सुबह आपसे स्टेशन पर मिलूँगा। | I'll see you at the station tomorrow morning. |
| कृपया रसोई की बत्ती बंद करो। | Please stop the kitchenlight. |
| आज बहुत गर्मी है। | It's so hot today. |

They are small, older models: short everyday sentences come out well, and longer or unusual ones less well (above,
"स्टेशन में आप मिलेंगे" and "Please stop the kitchenlight" are understandable but not quite right). A program that needs better translations can ask the
AI instead, in so many words: `note translated into Hindi by the AI`.

### A better Hindi translator for later: IndicTrans2

**IndicTrans2** (AI4Bharat, IIT Madras; MIT licence) translates between English and 22 Indian languages, Hindi
included, noticeably better than Opus-MT. Its models are on Hugging Face behind a free account and an agreement
(`ai4bharat/indictrans2-en-indic-dist-200M` and `...-indic-en-dist-200M`), so they aren't downloaded now. The
translation sentence was built so that it can take Opus-MT's place without any program changing: each translator
is a folder (`english-hindi`, `hindi-english`) with a `translator.toml` that says what kind of model it is and the
numbers the bridge needs, and `alankar/bridges/speech/speech_translate.c` is the only thing that knows each kind.
Adding IndicTrans2 means a new kind there (its tokenizer and its prompt of language tags) and new pins in
`speech.toml`; `translated into Hindi` stays the same.

NLLB-200 (Meta) was considered and left out: it is CC-BY-NC 4.0, non-commercial.

## Reading aloud: Windows' own voices

`read ... aloud` and `the speech of` use the voices that come with Windows, through SAPI, Windows' speech interface. Nothing
is downloaded, and nothing goes with a program: it uses the voices on the computer it runs on, through the interface
Windows provides for programs to speak with. They are part of Windows, under Windows' own licence. This laptop has
Microsoft David, Mark and Zira (English, United States). A Hindi voice (Microsoft Hemant or Kalpana) is added in
Windows' Settings: Time & language, Speech, Add voices, Hindi (India). Without one, a program asked to speak Hindi
stops and says exactly how to add it, and `alankar doctor` says so too.

### Piper voices: looked at, not used

Piper ([github.com/rhasspy/piper](https://github.com/rhasspy/piper), MIT, now archived) makes more natural voices on
the computer. It was looked at, and is not used:

- Its successor, `piper1-gpl`, is GPL-3.0.
- Each voice has its own licence, set by the recordings it was trained on.
  - **lessac** (US English) was trained on the Blizzard Challenge 2013 recordings. Their licence is for research only
    and "excludes ... using the Materials for any commercial purpose". Not allowed.
  - **pratham** and **priyamvada** (Hindi) are CC BY-NC-SA, non-commercial. Not allowed.
  - **alan** (British English) is "not licensed for commercial use".
  - **rohan** (Hindi) was trained on IIT Madras's IndicTTS recordings. Their licence, at
    `www.iitm.ac.in/donlab/indictts/downloads/license.pdf`, could not be read: the site didn't answer on 4 December
    2026 (twice). Unconfirmed, so not used.
- Nothing from Piper was downloaded. A Piper voice would only be added once its licence has been read and clearly
  allows commercial use, and with the user's approval.

## Understanding commands

`the command in heard out of commands` is Alankar's own code (`speech_common.c`). It splits what was heard into
words (in any script, so Hindi commands work too), finds each of a command's words in order, allows small
differences in spelling (each word's edit distance), and costs a little for each extra word. A command is chosen
only when it matches well enough; otherwise the answer is `""`. Nothing is downloaded.

## Privacy

Speech is heard, translated and read aloud on this computer; nothing is sent anywhere, except text a program
explicitly sends to the AI with `by the AI`. The microphone is turned on only by `a recording of ... seconds from
the microphone` (the signals pillar), and the AI rulebook tells a program writer to say when a program is listening
and to keep recordings to what the program needs. The tests never turn the microphone on: they hear speech that a
Windows voice made, written to files in a temporary folder that is deleted afterwards.
