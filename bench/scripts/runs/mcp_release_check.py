"""Check 'alankar mcp' from a built release, as an AI assistant (Claude Code, Claude Desktop) uses it: the MCP
Python SDK's own client starts the release's launcher over stdio, as an assistant does, and goes through what an
assistant does: the tools, the rulebook, writing, checking, building, testing and running (it answers the server's
question with yes, as the person would) and packaging.

The server runs as if nothing were installed: a new, empty Alankar home, a PATH with only the system's own
folders, and (on Windows) Visual Studio hidden. Prints PASS or FAIL for each step, then the counts; exit 1 on a
failure.

Usage (from a Python with the mcp SDK, such as the project's venv):
    python mcp_release_check.py LAUNCHER WORK
LAUNCHER: the release's alankar.cmd (Windows) or bin/alankar (Linux). WORK: an empty folder to work in.
"""

import os
import shutil
import sys
import time
from pathlib import Path

import anyio
import mcp_types as types
from mcp import Client, StdioServerParameters

TOOLS = {"rulebook", "reference", "list_programs", "read_program", "write_program", "check", "build", "test", "run",
         "package"}
TAX = """to tax a price:
    give back price times 1.18
test that tax 100 is 118
ask "Price?" and call it price
total is tax price
show "With tax: " joined with total with 2 decimal places
"""
BAD = 'show "Total: " joined wiht 5\n'


def text(result) -> str:
    return "\n".join(c.text for c in result.content if hasattr(c, "text"))


def server_environment(work: Path) -> dict[str, str]:
    """As a computer with nothing installed but this release."""
    home = work / "alankar-home"
    nothing = work / "nothing-installed"
    home.mkdir(parents=True, exist_ok=True)
    nothing.mkdir(parents=True, exist_ok=True)
    env = {"ALANKAR_HOME": str(home)}
    if sys.platform == "win32":
        keep = ("SystemRoot", "SystemDrive", "windir", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
                "USERNAME", "COMPUTERNAME", "PATHEXT", "ComSpec", "HOMEDRIVE", "HOMEPATH")
        env.update({k: os.environ[k] for k in keep if k in os.environ})
        system = os.environ["SystemRoot"]
        env["PATH"] = f"{system}\\System32;{system};{system}\\System32\\WindowsPowerShell\\v1.0"
        for hidden in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432"):   # (Visual Studio, and anything else)
            env[hidden] = str(nothing)
    else:
        env.update({k: os.environ[k] for k in ("HOME", "USER", "LANG", "TMPDIR") if k in os.environ})
        env["PATH"] = "/usr/bin:/bin"
    return env


def main() -> int:
    launcher, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if work.exists():
        shutil.rmtree(work)
    project = work / "project"
    project.mkdir(parents=True)
    if sys.platform == "win32":
        command, args = os.environ.get("ComSpec", "cmd.exe"), ["/c", str(launcher), "mcp", "--root", str(project)]
    else:
        command, args = str(launcher), ["mcp", "--root", str(project)]
    print(f"server: {command} {' '.join(args)}")
    print(f"environment: a new Alankar home, PATH {server_environment(work)['PATH']}"
          + (", Visual Studio hidden" if sys.platform == "win32" else ""))
    server = StdioServerParameters(command=command, args=args, cwd=str(project), env=server_environment(work))
    asked: list[str] = []

    async def person(context, params):
        asked.append(params.message)
        return types.ElicitResult(action="accept", content={"allow": True, "session": False})

    results: list[tuple[bool, str, str]] = []

    def step(name: str, ok: bool, said: str) -> None:
        said = " ".join(said.split())
        results.append((ok, name, said))
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {said[:300]}", flush=True)

    async def go():
        started = time.monotonic()
        async with Client(server, elicitation_callback=person, read_timeout_seconds=600) as client:
            step("starts over stdio", client.server_info.name == "alankar",
                 f"server {client.server_info.name} {client.server_info.version}, "
                 f"{time.monotonic() - started:.1f} s to start")
            names = {t.name for t in (await client.list_tools()).tools}
            step("lists its tools", TOOLS <= names, ", ".join(sorted(names)))
            basics = text(await client.call_tool("rulebook", {}))
            step("rulebook", basics.startswith("# The Alankar rulebook"), f"{len(basics)} characters: {basics[:60]}")
            found = text(await client.call_tool("reference", {"search": "read a file", "most": 1}))
            step("reference search", found.startswith("read"), found[:120])
            said = await client.call_tool("write_program", {"path": "tax.alk", "text": TAX})
            step("write_program (saves and checks)", not said.is_error and (project / "tax.alk").is_file(), text(said))
            said = await client.call_tool("write_program", {"path": "bad.alk", "text": BAD})
            said = await client.call_tool("check", {"path": "bad.alk"})
            step("check finds a mistake", "wiht" in text(said) or said.is_error, text(said))
            said = await client.call_tool("build", {"path": "tax.alk"})
            step("build", text(said).startswith("Built build/"), text(said))
            before = len(asked)
            said = await client.call_tool("test", {"path": "tax.alk", "input": "1\n"})
            step("test (asks the person first)", len(asked) > before and not said.is_error, text(said))
            before = len(asked)
            said = await client.call_tool("run", {"path": "tax.alk", "input": "250\n"})
            step("run in the sandbox (asks first)", len(asked) > before and "With tax: 295.00" in text(said)
                 and "sandbox" in text(said), text(said))
            before = len(asked)
            said = await client.call_tool("run", {"path": "bad.alk"})
            step("a program with mistakes isn't run, nobody is asked", len(asked) == before and "wiht" in text(said),
                 text(said))
            said = await client.call_tool("package", {"path": "tax.alk"})
            zips = list((project / "dist").glob("tax-*.zip"))
            step("package", "Packaged dist/tax-" in text(said) and bool(zips), text(said))

    try:
        anyio.run(go)
    except Exception as problem:   # (the server failing to start, or dying, is a result too)
        step("the session", False, f"{type(problem).__name__}: {problem}")
    passed = sum(1 for ok, _, _ in results if ok)
    print(f"{passed} passed, {len(results) - passed} failed; the person was asked {len(asked)} times")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
