# Plan: Alankar Mobile

*A plan only; nothing here is built yet. It comes after Alankar Studio in the plan, and reuses Studio's and the
documentation website's WebAssembly engine. Written 2026-12-07. Every time, size and cost below is an estimate,
to check again before work starts.*

Alankar Mobile is an iPhone and Android app for writing full Alankar programs on a phone, with AI help. It works
in three ways, and the person using it chooses:

| Mode | Where the program is compiled | Where it runs | Needs |
|---|---|---|---|
| **On the phone** (the default) | on the phone: the compiler, as WebAssembly | on the phone, inside the app | nothing: works offline |
| **The phone as a screen for your PC** | on your PC, by the real `alankar` | on your PC (or back on the phone, if built for the web) | your PC on, on the same Wi-Fi or through a secure tunnel |
| **Cloud build** (off until turned on) | on a cloud computer you pay for | where you choose | turning it on; it shows the cost and asks every time |

## 1. The shared engine (built once, for three uses)

Today `alankar build for web` already turns a program into WebAssembly (`alankar/backend/web.py`), but the
compiler itself is Python with llvmlite (LLVM) and Zig's linker, and none of those runs in a browser or on a
phone. The engine is the compiler made to run as WebAssembly. The documentation website's "try it" boxes, Alankar
Studio and Alankar Mobile all use the same one.

The choices:

| Way | Size the app carries | Work | Verdict |
|---|---|---|---|
| A. The Python compiler and LLVM, both built to WebAssembly (Pyodide, and LLVM built for WASI) | 60 to 90 MB | large: LLVM for WASI is hard to build and slow to start on a phone | no |
| **B. The Python front end (reading, checking: `alankar/reader`, `alankar/checker`) under Pyodide, and a new back end that writes WebAssembly directly, with no LLVM and no linker** | **12 to 18 MB** | medium | **recommended** |
| C. The whole compiler rewritten in a language that compiles to small WebAssembly (Rust or Zig) | 2 to 4 MB | very large, and two compilers to keep the same | later, if B is too slow |

How B works:
- **The front end runs as it is.** The Alankar compiler's reader and checker are plain Python, so they run
  unchanged under Pyodide (CPython built to WebAssembly; MPL-2.0).
- **A new back end, `alankar/backend/wasm_direct.py`,** writes the program's WebAssembly itself, from the same
  checked tree the LLVM back end uses.
- **The runtime is built once, on the PC.** Alankar's C runtime (text, lists, tables, files, numbers) is built by
  Zig to one `alankar-runtime.wasm` module. The program imports the runtime's functions, and the page joins the
  two modules when it starts them, so no linker is needed.
- **Every documentation example is the test.** Each one runs through both back ends, LLVM and direct, and the
  outputs must be the same (the docs tests from the learning documentation are reused).

On the phone the engine runs in the system's own web engine: WebKit (WKWebView) on iPhone and the Android System
WebView on Android. Both run WebAssembly. Compiling a 200-line program should take well under a second on a
recent phone; that is to be measured.

**What runs on the phone, and what doesn't.** A pillar whose libraries are C can run on the phone, if they are
built to WebAssembly: text, lists, tables, files (in the app's own folder), dates and times, sound (through the
web engine), simple games (on a canvas), and the internet (through the web engine's fetch). The heavy pillars
(networks with LibTorch, shapes with OpenCASCADE, video with FFmpeg, vision, PDFs) don't fit on a phone. For
those, the app says plainly that this program needs your PC, or the cloud, and offers the other two modes.

## 2. The three modes

### On the phone (default, offline)
- **Projects and files:** each project is a folder in the app's own storage. On iPhone it is visible in the Files
  app; on Android it can be exported. There is no account and nothing is uploaded.
- **The editor:** CodeMirror 6 (MIT), with Alankar's colours and completion, the same as Studio's. Phone touches:
  a row of keys for the words Alankar uses most (`show`, `if`, `for each`, `:`, quotes), and "explain this
  error" beside each error.
- **Running a program:** the output appears in the app. A program that asks a question gets a box to answer in. A
  game gets a full-screen canvas.

### The phone as a screen for your PC
- **Pairing:** on the PC, `alankar serve --phone` shows a QR code, and the phone scans it to pair. Pairing swaps
  keys once. After that every connection is TLS with those keys pinned, so no one else on the Wi-Fi can connect
  or listen.
- **What the PC does:** it compiles with the real `alankar`, so every pillar is there, and runs the program on
  the PC. Its output comes back to the phone line by line. A program built for the web can be sent back to run on
  the phone.
- **Away from home,** through a secure tunnel. Three choices; none is built in:
  - Tailscale (free for personal use; the person's own account).
  - WireGuard (GPL-2.0, but run as a separate program, so nothing is linked with Alankar).
  - Cloudflare Tunnel (free tier).
  The app never opens a port to the internet by itself.
- **The PC side is a new command,** `alankar serve`, about 600 lines of Python. It needs nothing new to install
  (Python's own `ssl` and `asyncio`).

### Cloud build (optional)
- **Off by default.** Turning it on asks for the person's own cloud account, for example their AWS profile. It is
  never Alankar's account.
- **It asks every time:** before each build it shows the estimated cost and waits for a yes.
- **A build** is one short-lived function: Linux, arm64, with the real `alankar` in a container image.
  - At AWS Lambda's arm64 price (about $0.0000133 per GB-second), a 30-second build with 2 GB costs about
    $0.0008, and is free within Lambda's free tier.
  - The image is kept in the person's own registry: about 1.5 GB with the heavy pillars, about $0.15 a month.
- **For heavy programs:** a long run, such as training a network, needs a GPU computer, with its price per hour
  shown first. That is a later step, and it reuses `alankar/bridges/cloud`.

## 3. AI help

The same help as `alankar write`: AI writes, explains and fixes Alankar, guided by Alankar's rulebook, so its
answers are real Alankar. The person chooses where it comes from:

| Where | How | Cost | Offline |
|---|---|---|---|
| An online provider (OpenRouter, Anthropic, OpenAI, ...) with **the person's own key** | the key is kept in the iPhone Keychain or the Android Keystore, never synced or uploaded anywhere else | the provider's prices, paid by the person | no |
| **A small model on the phone** | iPhone: Apple's on-device Foundation Models (iOS 26 and newer, on phones with Apple Intelligence), free. Any phone: a small open coding model run by llama.cpp (MIT), such as Qwen2.5-Coder 1.5B (Apache-2.0), 1.0 to 1.2 GB as a one-time optional download, shown and asked first | free | yes |
| **Ollama or LM Studio on the person's PC** | through the same pairing as the PC mode | free | needs the PC |

A small on-phone model is weaker. The app checks its answers by compiling them with the engine, and on an error
it shows the error to the model to fix, at most twice, before it shows the result.

## 4. App Store and Google Play rules on apps that run code

**Apple: App Review Guideline 2.5.2.** Read on 2026-12-07 from developer.apple.com/app-store/review/guidelines.
The guidelines' own marker says it also applies to apps notarized for the EU's other app marketplaces:

> "Apps should be self-contained in their bundles, and may not read or write data outside the designated
> container area, nor may they download, install, or execute code which introduces or changes features or
> functionality of the app, including other apps. Educational apps designed to teach, develop, or allow students
> to test executable code may, in limited circumstances, download code provided that such code is not used for
> other purposes. Such apps must make the source code provided by the app completely viewable and editable by the
> user."

Also in force:
- **2.5.6:** an app that browses the web must use WebKit. This app doesn't browse, but runs the engine in a
  WKWebView anyway.
- **4.7** is about mini apps and mini games offered in an app. As read, only from a summary, so to be read in full
  before submitting, its parts say the app may not expose native platform APIs to such software without Apple's
  permission (4.7.2), may not share data or permissions with it without asking each time (4.7.3), and must keep
  an index of it (4.7.4).

**Google Play: Device and Network Abuse policy.** Read on 2026-12-07:
- An app "may not download executable code (such as dex, JAR, .so files) from a source other than Google Play".
- "This restriction does not apply to code that runs in a virtual machine or an interpreter" that gives only
  indirect access to Android's APIs, "such as JavaScript in a webview or browser".
- Interpreted code loaded while the app runs must not allow breaking Google Play's policies.

**What this means, and how the app keeps to it on both stores:**
1. **Programs come from the person, never from a server.** The app never downloads code that adds features. The
   compiler and runtime are inside the app, updated only through the store.
2. **The source is always viewable and editable.** A program is shared only as its source text, which the person
   can read and change before running it. Compiled programs are never shared or downloaded. This also matches
   Apple's words for teaching apps.
3. **Programs run in WebAssembly, inside the system's web engine.** That is a virtual machine, so it fits Google's
   exception and Apple's WebKit rule. A program reaches only what the app offers: its own files, the screen, sound,
   the internet. It never gets the camera, contacts or location without asking each time, and has no native
   interface of its own (4.7.2 and 4.7.3).
4. **The app is a programming and learning tool,** with the 10 lessons of the learning documentation built in.
   The store listing says so plainly.
5. **The PC and cloud modes download no code to the phone:** the program runs on the PC or in the cloud. A program
   built for the web, sent back to the phone, is the person's own source compiled by their own PC, and it runs in
   the same WebAssembly sandbox.

Apps of this kind are already in both stores: Python, JavaScript and Swift learning apps. Even so, review can
differ app by app, so the first submission should be a TestFlight beta and a Google Play closed test.

## 5. How it is built

- **One app for both phones:** the editor and the engine are a web app, the same one Studio uses, inside a thin
  native shell made with Capacitor (MIT). The shell gives it files, the Keychain or Keystore, the QR scanner and
  the on-phone model.
  - The other choice was two native apps (SwiftUI and Kotlin). That would be about twice the work, and the engine
    would run in a web view anyway.
  - **Needs Node.js on the PC** to build the app. Node.js isn't installed now, so it will be asked about first.
- **iPhone apps can only be built and signed on a Mac** (Xcode). Two ways, with this repository public:
  - GitHub Actions' macOS computers, free for public repositories. **Recommended.**
  - A Mac of your own (a Mac mini, from about $599).
- **Testing:** the engine's tests run in the main suite (under Node.js or a headless browser). The app is tested
  on one iPhone and one Android phone, plus the stores' test programmes.

## 6. Estimates

**Time,** for one person working with Claude, in weeks:

| Part | Weeks |
|---|---|
| The engine (direct WebAssembly back end, runtime as WebAssembly, Pyodide packaging, its tests) | 4 to 6, **shared** with the documentation website and Studio, so counted there if they come first |
| The app: shell, projects, editor, running programs | 3 to 4 |
| PC mode (`alankar serve`, pairing, TLS, tunnel guide) | 2 to 3 |
| AI help (own keys, on-phone model, PC models) | 2 |
| Cloud build (optional, cost shown first) | 1 to 2 |
| Store submissions, beta tests, fixes from review | 2 to 4 (the stores' own waiting included) |
| **Total** | **14 to 21**, or **10 to 15** once the engine is done for Studio |

**Size:**
- **The app download:** about 25 to 40 MB. Pyodide and the compiler's Python files are 12 to 18 MB, the runtime
  about 1 MB, the editor about 1 MB, and the Capacitor shell 5 to 10 MB.
- **On the phone:** about 60 to 90 MB once installed.
- **The on-phone AI model,** optional: 1.0 to 1.2 GB more, downloaded only after asking.

**Cost:**

| What | Cost |
|---|---|
| Apple Developer Program (to publish on the App Store) | $99 a year |
| Google Play developer account | $25 once. New personal accounts must first run a closed test, with a minimum number of testers for two weeks, before going public: check the current numbers then |
| Building for iPhone | $0 with GitHub Actions on this public repository, or a Mac of your own |
| Cloud build | $0 unless turned on; about $0.001 a build, and about $0.15 a month for the stored image, all in the person's own account |
| AI | $0 with the on-phone model or a PC model; the provider's own prices with an own key |

## 7. Risks, and what to do about them

| Risk | What to do |
|---|---|
| App review decides the app runs code it shouldn't | Keep to the five points in section 4. Start with a TestFlight beta and a closed test. Keep the PC mode, which runs nothing on the phone, as a fallback |
| Pyodide is slow to start on older phones (2 to 5 s) | Start it once, while the editor opens. Keep it running. If it is still too slow, move to way C |
| The two back ends (LLVM and direct WebAssembly) give different results | Every documentation example and test program runs through both, and their outputs must be the same |
| Typing code on a phone is slow | The key row, completion, and AI that writes from a sentence. Programs in Alankar read as English, which helps |
| Licences | Pyodide (MPL-2.0, used unchanged), CodeMirror (MIT), Capacitor (MIT), llama.cpp (MIT), Qwen2.5-Coder (Apache-2.0). None is GPL; all allow commercial use |
