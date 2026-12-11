"""'alankar mcp': the MCP server AI assistants use, driven through the MCP Python SDK's own client (in the same
process), as Claude Code or VS Code would drive it."""

import os
import sys
import zipfile

import anyio
import mcp_types as types
import pytest
from mcp import Client, StdioServerParameters

from alankar.tools.mcp_app import make_server
from alankar.tools.mcp_server import Workspace

GOOD = """to tax a price:
    give back price times 1.18
test that tax 100 is 118
ask "Price?" and call it price
total is tax price
show "With tax: " joined with total with 2 decimal places
"""


def text(result) -> str:
    return "\n".join(c.text for c in result.content if hasattr(c, "text"))


class Person:
    """Answers the server's questions as the person would, and remembers them."""

    def __init__(self, allow=True, session=False, action="accept"):
        self.allow, self.session, self.action = allow, session, action
        self.asked: list[str] = []

    async def __call__(self, context, params):
        self.asked.append(params.message)
        if self.action != "accept":
            return types.ElicitResult(action=self.action)
        return types.ElicitResult(action="accept", content={"allow": self.allow, "session": self.session})


def session(root, calls, person=None, allow_run=False):
    """Run calls(client) against a server working in root; returns what it returns."""
    space = Workspace(root, allow_run)
    out = {}

    async def go():
        async with Client(make_server(space), elicitation_callback=person) as client:
            out["value"] = await calls(client)

    anyio.run(go)
    return out["value"]


def test_the_tools_and_what_they_say_about_themselves(tmp_path):
    async def calls(client):
        return (await client.list_tools()).tools, client.instructions
    tools, instructions = session(tmp_path, calls)
    named = {t.name: t for t in tools}
    assert set(named) == {"rulebook", "reference", "list_programs", "read_program", "write_program", "check",
                          "build", "package", "run", "test"}
    for name in ("rulebook", "reference", "list_programs", "read_program", "check"):
        assert named[name].annotations.read_only_hint, name
    assert named["write_program"].annotations.destructive_hint
    assert "permission" not in named["run"].input_schema["properties"]   # (the person answers that, not the AI)
    assert "rulebook" in instructions and len(instructions) < 4096


def test_writing_checks_and_mistakes_come_back_in_the_compilers_words(tmp_path):
    async def calls(client):
        return (text(await client.call_tool("write_program", {"path": "bad.alk", "text": "shwo 5\n"})),
                await client.call_tool("write_program", {"path": "../outside.alk", "text": "show 5\n"}),
                await client.call_tool("write_program", {"path": "notes.txt", "text": "show 5\n"}),
                text(await client.call_tool("check", {"path": "bad.alk"})),
                text(await client.call_tool("list_programs", {})))
    saved, outside, not_alk, checked, listed = session(tmp_path, calls)
    assert "Did you mean 'show'?" in saved and "Fix these" in saved
    assert outside.is_error and "outside the folder" in text(outside) and not (tmp_path.parent / "outside.alk").exists()
    assert not_alk.is_error and not (tmp_path / "notes.txt").exists()
    assert "1 mistake" in checked and "bad.alk" in listed


def test_a_program_runs_once_the_person_says_yes_in_the_sandbox(tmp_path):
    person = Person()

    async def calls(client):
        await client.call_tool("write_program", {"path": "tax.alk", "text": GOOD})
        return (text(await client.call_tool("run", {"path": "tax.alk", "input": "250\n"})),
                text(await client.call_tool("test", {"path": "tax.alk", "input": "1\n"})))
    ran, tested = session(tmp_path, calls, person)
    assert "With tax: 295.00" in ran and "exit code 0" in ran and "sandbox" in ran
    assert "passed: Line 3: test that tax 100 is 118" in tested
    assert len(person.asked) == 2 and person.asked[0].startswith("Run tax.alk in a sandbox")


def test_no_means_not_run(tmp_path):
    for person in (Person(allow=False), Person(action="decline"), Person(action="cancel")):
        async def calls(client):
            await client.call_tool("write_program", {"path": "tax.alk", "text": GOOD})
            return text(await client.call_tool("run", {"path": "tax.alk", "input": "250\n"}))
        said = session(tmp_path, calls, person)
        assert "said no" in said and "With tax" not in said


def test_a_program_with_mistakes_isnt_run_and_the_person_isnt_asked(tmp_path):
    person = Person()

    async def calls(client):
        await client.call_tool("write_program", {"path": "bad.alk", "text": "shwo 5\n"})
        return text(await client.call_tool("run", {"path": "bad.alk"}))
    said = session(tmp_path, calls, person)
    assert said.startswith("Not run: bad.alk has mistakes") and not person.asked


def test_dont_ask_again_lasts_the_session_but_never_covers_the_network(tmp_path):
    person = Person(session=True)

    async def calls(client):
        await client.call_tool("write_program", {"path": "tax.alk", "text": GOOD})
        first = text(await client.call_tool("run", {"path": "tax.alk", "input": "1\n"}))
        second = text(await client.call_tool("run", {"path": "tax.alk", "input": "2\n"}))
        third = text(await client.call_tool("run", {"path": "tax.alk", "input": "3\n", "network": True}))
        return first, second, third
    first, second, third = session(tmp_path, calls, person)
    assert "With tax: 1.18" in first and "With tax: 2.36" in second and "With tax: 3.54" in third
    assert len(person.asked) == 2 and "no sandbox" in person.asked[1]


def test_an_assistant_that_cant_ask_runs_nothing_unless_the_person_allowed_it(tmp_path):
    async def calls(client):
        await client.call_tool("write_program", {"path": "tax.alk", "text": GOOD})
        return (text(await client.call_tool("run", {"path": "tax.alk", "input": "250\n"})),
                text(await client.call_tool("run", {"path": "tax.alk", "input": "250\n", "network": True})))
    plain, network = session(tmp_path, calls)
    assert "can't ask the person" in plain and "--allow-run" in plain
    assert "needs the person's yes" in network
    plain, network = session(tmp_path, calls, allow_run=True)
    assert "With tax: 295.00" in plain and "sandbox" in plain
    assert "needs the person's yes" in network


def test_build_and_package(tmp_path):
    async def calls(client):
        await client.call_tool("write_program", {"path": "tax.alk", "text": GOOD})
        return (text(await client.call_tool("package", {"path": "tax.alk"})),
                await client.call_tool("build", {"path": "tax.alk", "target": "android"}),
                await client.call_tool("build", {"path": "tax.alk", "target": "the moon"}))
    packaged, phone, moon = session(tmp_path, calls)
    assert "Packaged dist/tax-" in packaged
    archive = next((tmp_path / "dist").glob("tax-*.zip"))
    names = zipfile.ZipFile(archive).namelist()
    assert "tax/README.txt" in names and any(n.startswith("tax/tax") for n in names)
    assert phone.is_error and "step 16" in text(phone) and "'web'" in text(phone)
    assert moon.is_error and "Choose one of" in text(moon)


@pytest.mark.parametrize("target", ["linux", "web"])
def test_build_for_other_computers(tmp_path, target):
    async def calls(client):
        await client.call_tool("write_program", {"path": "tax.alk", "text": GOOD})
        return text(await client.call_tool("build", {"path": "tax.alk", "target": target}))
    said = session(tmp_path, calls)
    assert said.startswith("Built build/"), said


def test_over_stdio_as_an_assistant_starts_it(tmp_path):
    """'alankar mcp' as its own process, spoken to over its stdin and stdout, as Claude Code starts it: a build
    in the middle (the compiler and linker run) must not put anything else on the wire."""
    server = StdioServerParameters(command=sys.executable, args=["-m", "alankar", "mcp", "--allow-run"],
                                   cwd=str(tmp_path), env={k: v for k, v in os.environ.items() if k == "PYTHONPATH"
                                                           or k.upper() == "PATH"})

    async def calls(client):
        await client.call_tool("write_program", {"path": "tax.alk", "text": GOOD})
        return (text(await client.call_tool("build", {"path": "tax.alk"})),
                text(await client.call_tool("run", {"path": "tax.alk", "input": "250\n"})),
                client.server_info.name)
    out = {}

    async def go():
        async with Client(server, read_timeout_seconds=300) as client:
            out["value"] = await calls(client)
    anyio.run(go)
    built, ran, name = out["value"]
    assert name == "alankar" and built.startswith("Built build/")
    assert "With tax: 295.00" in ran and "sandbox" in ran
    assert (tmp_path / "tax.alk").is_file()


def test_the_rulebook_tools(tmp_path):
    async def calls(client):
        return (text(await client.call_tool("rulebook", {})),
                text(await client.call_tool("rulebook", {"topic": "website"})),
                text(await client.call_tool("reference", {"search": "read a file", "most": 1})),
                await client.read_resource("alankar://rulebook"))
    basics, website, found, whole = session(tmp_path, calls)
    assert basics.startswith("# The Alankar rulebook") and "## Topics" in basics
    assert website.startswith("- A website")
    assert found.startswith("read: ")
    assert "## The sentences" in whole.contents[0].text
