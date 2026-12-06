# Handoff: where Alankar's work stands, and what comes next

Updated 2026-12-06. Earlier handoffs: [Linux steps 4 and 5](handoff-linux.md) (finished and merged).

## Just done

Commit a84bbd4, "Reading JSON, the Apache-2.0 licence, and four messages that say what to write":
- JSON reading (`alankar/bridges/json_reading`): `the JSON in`, reading inside with `'s`, `item ... of`, `for
  each`, `the fields of`, `the length of`, `the kind of`, `is null`, and `as text`, `as a number`, `as a whole
  number`, `as yes or no`, `as a list of ...`, `as a table of ...`. Messages say where the mistake is. Windows,
  Linux and web pages.
- LICENSE (Apache-2.0) and NOTICE (Copyright 2026 ALANKAR SHARMA).
- Four message fixes: comparing with symbols, "an expense", a control called `item`, and `the number in`.
- The notes file `alankar language important.txt` is untracked and ignored. It held no secret, so history was not
  rewritten.

It is pushed only once both full suites pass on it. This handoff and the plan's move go in the commit after it.

## The queue, in order

1. **Self-contained Alankar.** Plan and the owner's decisions: [plan-self-contained.md](plan-self-contained.md).
   The user installs one thing: no Python, no Git, no Microsoft C++ Build Tools, no admin rights.
   - The parts: a private Python; Zig's lld-link and MinGW-w64 instead of Microsoft's linker; every C/C++ bridge
     prebuilt at release time; installers (Inno Setup per-user, and a Linux tarball, later an AppImage, later
     winget); a small core with pillars downloaded on demand; an offline bundle; signed add-on packs and
     `alankar update`; proof on a clean machine.
   - **Hard rule:** no capability lost, no benchmark more than 3% slower, built programs still need nothing
     installed. Any trade-off that can't be avoided: ask the owner first.
   - When it works: the README's install section becomes "download one file and run it", with the core's download
     size, installed size and minimum PC.
2. **The Alankar Mobile plan** ([plans/alankar-mobile.md](plans/alankar-mobile.md)): written and committed as a
   plan only. Revisit it after the self-contained work, since the mobile app reuses the same WebAssembly engine
   and pack format. Don't build it until the owner says so.
3. **README and learning docs.** The README, the lessons, the cookbook and the generated reference are written and
   tested; every example is built and run by `tests/test_learning_docs.py`. Still to do: the README's install
   section after part 1, and new lessons or recipes for whatever parts 1 and 4 add.
4. **Alankar for AI tools:** `alankar new` (a new project with everything an AI assistant needs), the rulebook (the
   rules an AI follows to write correct Alankar, from `alankar/ai/writer.py`), and an MCP server (`alankar mcp`,
   so AI tools can check, build, run and test Alankar programs); plus a plan for using it remotely.
5. **The documentation website.** It uses `docs/learn`, `docs/cookbook` and `docs/reference` as they are (front
   matter, relative links, tested examples: see [writing-docs.md](writing-docs.md)), with "try it" boxes running
   the WebAssembly engine.

## Standing rules (the owner's)

- **The repository is public.**
  - Never commit binaries, anything from `~/.alankar/cache`, NVIDIA's or LibTorch's files, or secrets.
  - Check the staged files for secrets and binaries before every push.
  - Never rewrite history without asking.
- **Before any download or install,** say its size and licence. Never use `sudo`: give the exact command for the
  owner to run. An administrator prompt: stop and ask. Node.js and the AWS CLI: not without asking.
- **Don't sign up for or buy anything;** give the exact cost first.
- **No GPL linking.** libstdc++ under the GCC Runtime Library Exception is accepted; FFmpeg is LGPL-only; nothing
  from QEMU is bundled.
- **Never write to real disks, partitions or boot settings.**
- **Committing and pushing:**
  - Write the commit message with the Write tool, commit with `git commit -F`, then check it.
  - Messages end with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
  - Never commit `.claude/commands/`.
  - Push to master only after both full suites pass: Windows, then the Linux clone suite, never at the same time.
- **Running commands:**
  - Every test command has a timeout.
  - No command that reads stdin without a heredoc or a pipe, and never `< /dev/null` together with a heredoc.
  - No code edits through bash heredocs (backslashes get mangled): use Edit or Write.
  - A pytest run beside another uses its own `--basetemp`.
- **In WSL:** uv and the pinned lock files.
