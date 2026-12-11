"""The MCP server's tools (see mcp_server.py), through the official MCP Python SDK. Only `alankar mcp` imports
this module, so the rest of Alankar works without the SDK."""

from typing import Annotated

import anyio.to_thread
from mcp.server.mcpserver import Context, Elicit, ElicitationResult, MCPServer, Resolve
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from .. import __version__
from ..ai import rulebook as book
from ..errors import AlankarError
from . import sandbox
from .mcp_server import (INSTRUCTIONS, Workspace, build_text, check_program, check_text, package_program,
                         program_text, programs_text, run_built, save_program)

READING = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITING = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False)
MAKING = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)
RUNNING = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True)


class Permission(BaseModel):
    """What the person is asked before a program runs."""
    allow: bool = Field(True, title="Run it", description="Run the program now")
    session: bool = Field(False, title="Don't ask again",
                          description="Run programs in the sandbox for the rest of this session without asking")


def said(fn, *args):
    """A mistake (a missing file, a path outside the folder) goes back to the assistant as the tool's error."""
    try:
        return fn(*args)
    except AlankarError as mistake:
        raise ToolError(str(mistake)) from mistake


def check_text_of(path) -> tuple[bool, str]:
    from ..compiler import read_source
    return check_text(read_source(path), path)


def question(name: str, network: bool, testing: bool) -> str:
    what = "Run the tests of" if testing else "Run"
    return f"{what} {name} {sandbox.isolation_text(network)}? Its files are kept in .alankar/runs."


class NotAsked(BaseModel):
    """The person wasn't asked: already allowed (allow True), or the assistant can't ask (why)."""
    allow: bool
    why: str = ""


def can_ask(ctx: Context) -> bool:
    """Whether the assistant can ask the person a question (form elicitation)."""
    capabilities = ctx.client_capabilities
    elicitation = capabilities.elicitation if capabilities is not None else None
    return elicitation is not None and (elicitation.form is not None or elicitation.url is None)


def asking(space: Workspace, ctx: Context, what: str, network: bool):
    """What to ask the person before a run (Elicit, which the SDK sends the way the protocol in use wants), or,
    without asking, NotAsked. 'Don't ask again' and --allow-run cover sandboxed runs only."""
    if space.runs_allowed and not network:
        return NotAsked(allow=True)
    if can_ask(ctx):
        return Elicit(what, Permission)
    if space.allow_run and not network:
        return NotAsked(allow=True)
    if network:
        return NotAsked(allow=False, why=(
            "Not run: a run with the network needs the person's yes, and this assistant can't ask them (it doesn't "
            "support MCP elicitation). Ask them to run it in a terminal: 'alankar run FILE'."))
    return NotAsked(allow=False, why=(
        "Not run: this assistant can't ask the person first (it doesn't support MCP elicitation). If they want "
        "programs run here, in the sandbox, they can add --allow-run to the 'alankar mcp' command in the "
        "assistant's settings. Or ask them to run it in a terminal: 'alankar run FILE'."))


def answered(space: Workspace, outcome, network: bool) -> str | None:
    """None if the program may run; otherwise why not."""
    if outcome.action != "accept":
        return "The person said no: it wasn't run."
    answer = outcome.data
    if isinstance(answer, NotAsked):
        return None if answer.allow else answer.why
    if not answer.allow:
        return "The person said no: it wasn't run."
    if answer.session and not network:
        space.runs_allowed = True
    return None


def make_server(space: Workspace) -> MCPServer:
    server = MCPServer("alankar", title="Alankar", version=__version__, instructions=INSTRUCTIONS,
                       website_url="https://github.com/hackingnuts-dev/alankar")

    @server.tool(annotations=READING)
    def rulebook(topic: str = "") -> str:
        """How to write Alankar. With no topic: the basics (how to work, the rules every program follows, the
        maths words, and the list of topics). With a topic (such as 'A website', 'A program with a window',
        'Shapes', 'A game', or any word): that topic's rules. Read the basics before writing any program."""
        return book.topic(topic) if topic.strip() else book.basics()

    @server.tool(annotations=READING)
    def reference(search: str, most: int = 8) -> str:
        """Find Alankar's sentences and maths by words ('read a file', 'button', 'decimal places'): each with what
        it means, its forms and examples. Use only sentences found here or in the rulebook."""
        return book.search(search, most)

    @server.tool(annotations=READING)
    def list_programs() -> str:
        """The Alankar programs (.alk files) in the folder this server works in."""
        return said(programs_text, space)

    @server.tool(annotations=READING)
    def read_program(path: str) -> str:
        """The text of a program in the folder (path such as 'hello.alk')."""
        return said(program_text, space, path)

    @server.tool(annotations=WRITING)
    def write_program(path: str, text: str) -> str:
        """Save a program (the whole text) as path in the folder, replacing it if it is there, and check it.
        Fix every mistake it reports, then save again."""
        return said(save_program, space, path, text)

    @server.tool(annotations=READING)
    def check(path: str) -> str:
        """Check a program for mistakes without building it; the compiler says each one and how to fix it."""
        return said(check_program, space, path)

    @server.tool(annotations=MAKING)
    def build(path: str, target: str = "this computer") -> str:
        """Build a program into build/<target>/ in the folder. target: 'this computer' (the default), 'windows',
        'linux', 'web' (a page), or a board: 'esp32', 'uno', 'pico', 'arduino'."""
        return said(build_text, space, path, target)

    @server.tool(annotations=MAKING)
    def package(path: str, target: str = "this computer") -> str:
        """Build a program and put it, ready to share, in dist/<program>-<target>.zip (with a README). target as
        for 'build'. Phones aren't a target yet; 'web' works in a phone's browser."""
        return said(package_program, space, path, target)

    def mistakes(path: str) -> NotAsked | None:
        """A program with mistakes isn't run, and the person isn't asked: the assistant fixes them first."""
        clean, text = check_text_of(said(space.existing, path))
        return None if clean else NotAsked(allow=False, why=f"Not run: {path} has mistakes. {text}")

    def ask_to_run(path: str, ctx: Context, network: bool = False):
        return mistakes(path) or asking(space, ctx, question(path, network, False), network)

    def ask_to_test(path: str, ctx: Context):
        return mistakes(path) or asking(space, ctx, question(path, False, True), False)

    @server.tool(annotations=RUNNING)
    async def run(path: str, permission: Annotated[ElicitationResult[Permission], Resolve(ask_to_run)],
                  input: str = "", words: list[str] | None = None, seconds: float = 30,
                  network: bool = False) -> str:
        """Build a program and run it, after asking the person, in a sandbox: its own folder (with a copy of the
        data files beside the program), no network, no other files, time and memory limits. input: the answers
        to its questions, one per line. words: the words typed after its name. seconds: the time limit (up to
        300). network: only for programs that need it (a website); it then runs without the sandbox."""
        why_not = answered(space, permission, network)
        if why_not:
            return why_not
        return await anyio.to_thread.run_sync(
            lambda: said(run_built, space, path, input, list(words or []), seconds, network))

    @server.tool(annotations=RUNNING)
    async def test(path: str, permission: Annotated[ElicitationResult[Permission], Resolve(ask_to_test)],
                   input: str = "", seconds: float = 60) -> str:
        """Run a program's 'test that' sentences (after asking the person, in the same sandbox as 'run') and say
        which pass. The rest of the program runs after them, so give the answers to its questions as input, as
        for 'run'."""
        why_not = answered(space, permission, False)
        if why_not:
            return why_not
        return await anyio.to_thread.run_sync(
            lambda: said(run_built, space, path, input, [], seconds, False, True))

    @server.resource("alankar://rulebook", name="rulebook", title="The Alankar rulebook (all of it)",
                     mime_type="text/markdown")
    def whole_rulebook() -> str:
        return book.rulebook()

    return server
