"""Packs: signed add-ons for Alankar (docs/plan-self-contained.md, part 7).

A pack is a folder, or a .alkpack file (a zip of the folder), holding:

    pack.toml            its name, version, the Alankar versions it works with, and every file with its size, SHA-256
                         and licence
    pack.toml.minisig    the signature of pack.toml, made by minisign; since pack.toml holds every file's SHA-256, it
                         signs them all
    shapes.alk           the file named after the pack: what 'use the shapes package' reads (its sentences are taught
                         in Alankar, and it may use C functions from the pack's libraries)
    systems/windows-x86_64/shapes.obj, systems/linux-x86_64/shapes.obj
                         libraries prebuilt for each system: installed beside shapes.alk, only the one for this
                         computer
    tests/*.alk          its tests ('test that' sentences), which 'alankar pack check' and 'alankar doctor' run

'alankar pack add shapes-1.0.0.alkpack' checks the signature and every file, says what the pack is, who signed it,
its size and licences, and asks; then it is kept in ~/.alankar/packs/shapes/1.0.0/. Programs use it exactly as a
package: 'use the shapes package, version 1' (a packages folder next to the program comes first).

Trust: a pack must be signed by Alankar's own key (alankar/toolchain/alankar-signing.pub), or by a key the person
chose to trust ('alankar pack trust their.pub', kept in ~/.alankar/trusted-keys). An unsigned pack is only installed
when the person asks for it by name ('alankar pack add ... --unsigned'), and a pack whose signature is wrong is
never installed. Each time a program uses an installed pack, its signature and files are checked again: a pack
changed after it was installed isn't used.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import sys
import tomllib
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .bridges.build import alankar_home

MANIFEST = "pack.toml"
SIGNATURE = "pack.toml.minisig"
RECORD = "installed.toml"          # written when a pack is installed: how it was trusted
SUFFIX = ".alkpack"
ALANKAR_KEY = Path(__file__).resolve().parent / "toolchain" / "alankar-signing.pub"
NAME = re.compile(r"[a-z][a-z0-9_]*\Z")
VERSION = re.compile(r"\d+\.\d+\.\d+\Z")
MAX_PACK = 2_000_000_000           # (a pack larger than this is refused before anything is unpacked)


class PackProblem(Exception):
    """Why a pack can't be installed or used, in plain English."""


def this_system() -> str:
    return ("windows" if sys.platform == "win32" else "linux" if sys.platform.startswith("linux") else sys.platform) \
        + "-x86_64"


def packs_folder() -> Path:
    return alankar_home() / "packs"


def trusted_keys_folder() -> Path:
    return alankar_home() / "trusted-keys"


# --- versions --------------------------------------------------------------------------------------------------------

def version_key(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def fits(version: str, wanted: str) -> bool:
    """Does Alankar's version fit what a pack says it works with? 'wanted' is a list of comparisons separated by
    commas: ">=0.1, <0.3", or a version alone ("0.1": any 0.1.x)."""
    def three(parts: tuple[int, ...]) -> tuple[int, ...]:
        return (parts + (0, 0, 0))[:3]

    have = three(version_key(version))
    for part in (p.strip() for p in wanted.split(",")):
        match = re.fullmatch(r"(>=|<=|==|>|<)?\s*(\d+(?:\.\d+){0,2})", part)
        if not match:
            raise PackProblem(f"'{part}' isn't a version Alankar understands (for example \">=0.1, <0.3\" or "
                              f"\"0.1\").")
        how, asked = match.group(1), version_key(match.group(2))
        if how in (None, "=="):          # "0.1": any 0.1.x; "0.1.2": exactly that
            ok = have[:len(asked)] == asked
        else:
            ok = {">=": have >= three(asked), "<=": have <= three(asked), ">": have > three(asked),
                  "<": have < three(asked)}[how]
        if not ok:
            return False
    return True


def alankar_version() -> str:
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version("alankar")
    except PackageNotFoundError:
        from .own_folder import OWN_FOLDER
        with open(OWN_FOLDER / "pyproject.toml", "rb") as f:
            return tomllib.load(f)["project"]["version"]


# --- reading a pack --------------------------------------------------------------------------------------------------

@dataclass
class PackFile:
    path: str        # as in the pack: "shapes.alk", "systems/windows-x86_64/shapes.obj"
    size: int
    sha256: str
    licence: str

    @property
    def installed_as(self) -> str | None:
        """Where it goes when installed here: a library for another system isn't installed (None)."""
        parts = PurePosixPath(self.path).parts
        if parts[0] == "systems":
            return "/".join(parts[2:]) if len(parts) > 2 and parts[1] == this_system() else None
        return self.path


@dataclass
class Pack:
    name: str
    version: str
    alankar: str
    description: str
    licence: str
    files: list[PackFile]
    tests: list[str] = field(default_factory=list)
    manifest: bytes = b""

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def licences(self) -> list[str]:
        return sorted({self.licence, *(f.licence for f in self.files)})


def _safe_path(text: str) -> str:
    path = PurePosixPath(text)
    if (not text or "\\" in text or path.is_absolute() or ".." in path.parts or ":" in text
            or text in (MANIFEST, SIGNATURE, RECORD)):
        raise PackProblem(f"'{text}' isn't a path a pack may hold (paths are relative, with '/', and stay inside the "
                          f"pack).")
    return path.as_posix()


def read_manifest(data: bytes) -> Pack:
    try:
        table = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as problem:
        raise PackProblem(f"{MANIFEST} can't be read: {problem}") from None
    about = table.get("pack")
    if not isinstance(about, dict):
        raise PackProblem(f"{MANIFEST} has no [pack] table (its name, version, alankar, description and licence).")
    for key in ("name", "version", "alankar", "description", "licence"):
        if not isinstance(about.get(key), str) or not about[key].strip():
            raise PackProblem(f"{MANIFEST} doesn't say the pack's {key} ({key} = \"...\" in [pack]).")
    if not NAME.match(about["name"]):
        raise PackProblem(f"'{about['name']}' isn't a pack name: lowercase letters, digits and '_', starting with a "
                          f"letter.")
    if not VERSION.match(about["version"]):
        raise PackProblem(f"'{about['version']}' isn't a pack version: three whole numbers, such as 1.0.0.")
    fits("0.0.0", about["alankar"])   # (only to check it can be read)
    files, seen = [], set()
    for entry in table.get("file", []):
        try:
            item = PackFile(_safe_path(entry["path"]), int(entry["size"]), str(entry["sha256"]).lower(),
                            str(entry["licence"]))
        except (KeyError, TypeError, ValueError):
            raise PackProblem(f"A [[file]] in {MANIFEST} needs its path, size, sha256 and licence.") from None
        if item.path in seen:
            raise PackProblem(f"{MANIFEST} lists {item.path} twice.")
        if not re.fullmatch(r"[0-9a-f]{64}", item.sha256):
            raise PackProblem(f"{item.path}'s sha256 in {MANIFEST} isn't a SHA-256.")
        seen.add(item.path)
        files.append(item)
    pack = Pack(about["name"], about["version"], about["alankar"], about["description"], about["licence"], files,
                [_safe_path(t) for t in about.get("tests", [])], data)
    if f"{pack.name}.alk" not in seen:
        raise PackProblem(f"The {pack.name} pack has no {pack.name}.alk: the file 'use the {pack.name} package' reads.")
    for test in pack.tests:
        if test not in seen:
            raise PackProblem(f"The test {test} isn't one of the pack's files.")
    return pack


class _Source:
    """The files of a pack, in a folder or a .alkpack."""

    def __init__(self, where: Path):
        self.where = Path(where)
        self.zip = None
        if self.where.is_file():
            if self.where.stat().st_size > MAX_PACK:
                raise PackProblem(f"{self.where.name} is larger than a pack may be.")
            try:
                self.zip = zipfile.ZipFile(self.where)
            except zipfile.BadZipFile:
                raise PackProblem(f"{self.where.name} isn't a pack (a .alkpack is a zip).") from None
        elif not self.where.is_dir():
            raise PackProblem(f"There is no pack at {self.where}.")

    def names(self) -> list[str]:
        if self.zip:
            return [i.filename for i in self.zip.infolist() if not i.is_dir()]
        return sorted(p.relative_to(self.where).as_posix() for p in self.where.rglob("*")
                      if p.is_file() and "__pycache__" not in p.parts)

    def has(self, name: str) -> bool:
        return name in self.names()

    def read(self, name: str) -> bytes:
        if self.zip:
            return self.zip.read(name)
        return (self.where / name).read_bytes()

    def close(self):
        if self.zip:
            self.zip.close()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- trust -----------------------------------------------------------------------------------------------------------

def trusted_keys() -> list[tuple[str, object]]:
    """(where the key comes from, the key): Alankar's own, and those the person chose to trust."""
    from .bridges.signatures import SignatureProblem, public_key
    keys = [("Alankar's own key", public_key(ALANKAR_KEY.read_text(encoding="utf-8")))]
    folder = trusted_keys_folder()
    if folder.is_dir():
        for file in sorted(folder.glob("*.pub")):
            try:
                keys.append((f"a key you trusted ({file.name})", public_key(file.read_text(encoding="utf-8"))))
            except (SignatureProblem, UnicodeDecodeError):
                continue
    return keys


def check_signature(manifest: bytes, signature_text: str) -> str:
    """Who signed this pack.toml ("Alankar's own key (number ...)"), or PackProblem if no trusted key did."""
    import tempfile
    from .bridges.signatures import SignatureProblem, signature
    try:
        signed = signature(signature_text)
    except SignatureProblem as problem:
        raise PackProblem(f"The pack's signature can't be read: {problem}") from None
    keys = [(who, key) for who, key in trusted_keys() if key.key_id == signed.key_id]
    if not keys:
        raise PackProblem(f"The pack was signed with a key you don't trust (number "
                          f"{signed.key_id[::-1].hex().upper()}). If you know whose it is and trust them: 'alankar "
                          f"pack trust' and their public key file.")
    who, key = keys[0]
    from .bridges.signatures import verify
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / MANIFEST
        copy.write_bytes(manifest)
        try:
            verify(copy, signature_text, key)
        except SignatureProblem as problem:
            raise PackProblem(f"The pack's signature is wrong: {problem}") from None
    return f"{who} (number {key.number})"


def examine(where: Path, unsigned: bool = False) -> tuple[Pack, str]:
    """Read and check a pack (a folder or a .alkpack) before it is installed: (the pack, who signed it). Every file
    must be listed in pack.toml with its size and SHA-256, and nothing else may be in the pack."""
    source = _Source(where)
    try:
        names = source.names()
        if MANIFEST not in names:
            raise PackProblem(f"{Path(where).name} has no {MANIFEST}, so it isn't a pack.")
        manifest = source.read(MANIFEST)
        pack = read_manifest(manifest)
        if SIGNATURE in names:
            signer = check_signature(manifest, source.read(SIGNATURE).decode("utf-8", "replace"))
        elif unsigned:
            signer = "nobody: it isn't signed, and you asked for it by name"
        else:
            raise PackProblem(f"The {pack.name} pack isn't signed ({SIGNATURE} is missing). An unsigned pack is only "
                              f"installed if you ask for it by name: 'alankar pack add {where} --unsigned'.")
        listed = {f.path: f for f in pack.files}
        extra = [n for n in names if n not in listed and n not in (MANIFEST, SIGNATURE)]
        if extra:
            raise PackProblem(f"The pack holds files its {MANIFEST} doesn't list: {', '.join(extra[:5])}.")
        for item in pack.files:
            if item.path not in names:
                raise PackProblem(f"{item.path}, listed in {MANIFEST}, isn't in the pack.")
            data = source.read(item.path)
            if len(data) != item.size or _sha256(data) != item.sha256:
                raise PackProblem(f"{item.path} isn't the file {MANIFEST} lists (its size or SHA-256 differ): the "
                                  f"pack has been changed. Don't use it.")
        if not fits(alankar_version(), pack.alankar):
            raise PackProblem(f"The {pack.name} pack {pack.version} works with Alankar {pack.alankar}, and this is "
                              f"Alankar {alankar_version()}.")
        return pack, signer
    finally:
        source.close()


def describe(pack: Pack, signer: str) -> list[str]:
    from .tools.install import size_text
    here = [f for f in pack.files if f.installed_as is not None]
    return [f"The {pack.name} pack, version {pack.version}: {pack.description}",
            f"  signed by {signer}",
            f"  {len(here)} files, {size_text(sum(f.size for f in here))}; licences: {', '.join(pack.licences)}",
            f"  works with Alankar {pack.alankar}"]


def install(where: Path, unsigned: bool = False, ask=None, say=print) -> Path | None:
    """Install a pack into ~/.alankar/packs/NAME/VERSION. ask(question) -> bool is asked before anything is
    written (None: don't ask). None if the answer was no."""
    pack, signer = examine(where, unsigned)
    for line in describe(pack, signer):
        say(line)
    target = packs_folder() / pack.name / pack.version
    if target.exists():
        say(f"  (version {pack.version} is installed already: it will be replaced)")
    if ask is not None and not ask("Install it?"):
        say("Nothing was installed.")
        return None
    source = _Source(where)
    part = target.with_name(target.name + ".part")
    try:
        if part.exists():
            shutil.rmtree(part)
        part.mkdir(parents=True)
        for item in pack.files:
            data = source.read(item.path)
            if len(data) != item.size or _sha256(data) != item.sha256:   # (read again: it may have changed since)
                raise PackProblem(f"{item.path} changed while it was being installed. Nothing was installed.")
            if item.installed_as is None:
                continue
            out = part / item.installed_as
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
        (part / MANIFEST).write_bytes(pack.manifest)
        if source.has(SIGNATURE):
            (part / SIGNATURE).write_bytes(source.read(SIGNATURE))
        (part / RECORD).write_text(
            "# written by 'alankar pack add': how this pack was trusted when it was installed\n"
            f"signed = {'false' if not source.has(SIGNATURE) else 'true'}\n"
            f"signer = {_toml_text(signer)}\n", encoding="utf-8", newline="\n")
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    finally:
        source.close()
    if target.exists():
        shutil.rmtree(target)
    part.rename(target)
    say(f"Installed: {target}")
    say(f"Programs use it with 'use the {pack.name} package, version {pack.version.split('.')[0]}'.")
    return target


def _toml_text(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


# --- installed packs -------------------------------------------------------------------------------------------------

def is_installed_pack(folder: Path) -> bool:
    """Is this package folder an installed pack (inside ~/.alankar/packs)?"""
    try:
        Path(folder).resolve().relative_to(packs_folder().resolve())
        return True
    except ValueError:
        return False


def problem_with(folder: Path) -> str | None:
    """Check an installed pack again, as each program that uses it does: None if it's as it was installed, or what
    is wrong."""
    folder = Path(folder)
    try:
        manifest = (folder / MANIFEST).read_bytes()
        pack = read_manifest(manifest)
        record = tomllib.loads((folder / RECORD).read_text(encoding="utf-8"))
    except (OSError, PackProblem, tomllib.TOMLDecodeError) as problem:
        return f"its {MANIFEST} or {RECORD} is missing or damaged ({problem})"
    if (folder / SIGNATURE).is_file():
        try:
            check_signature(manifest, (folder / SIGNATURE).read_text(encoding="utf-8"))
        except PackProblem as problem:
            return str(problem)
    elif record.get("signed") is not False:
        return f"its signature ({SIGNATURE}) is gone"
    wanted = {f.installed_as: f for f in pack.files if f.installed_as is not None}
    for name, item in wanted.items():
        path = folder / name
        if not path.is_file():
            return f"{name} is missing"
        data = path.read_bytes()
        if len(data) != item.size or _sha256(data) != item.sha256:
            return f"{name} has been changed since it was installed"
    for path in folder.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            name = path.relative_to(folder).as_posix()
            if name not in wanted and name not in (MANIFEST, SIGNATURE, RECORD):
                return f"{name} was added since it was installed"
    return None


def installed() -> list[tuple[str, str, Path]]:
    """(name, version, folder) of every installed pack."""
    found = []
    root = packs_folder()
    if root.is_dir():
        for name in sorted(p for p in root.iterdir() if p.is_dir()):
            for version in sorted((v for v in name.iterdir() if v.is_dir() and VERSION.match(v.name)),
                                  key=lambda v: version_key(v.name)):
                found.append((name.name, version.name, version))
    return found


def remove(name: str, version: str | None = None, say=print) -> int:
    gone = [(n, v, f) for n, v, f in installed() if n == name and (version is None or v == version)]
    if not gone:
        say(f"No {name} pack{' ' + version if version else ''} is installed.")
        return 1
    for n, v, folder in gone:
        shutil.rmtree(folder)
        say(f"Removed the {n} pack {v}.")
    try:
        (packs_folder() / name).rmdir()
    except OSError:
        pass
    return 0


def trust(key_file: Path, ask=None, say=print) -> int:
    """Trust another publisher's public key for packs."""
    from .bridges.signatures import SignatureProblem, public_key
    try:
        text = Path(key_file).read_text(encoding="utf-8")
        key = public_key(text)
    except (OSError, UnicodeDecodeError, SignatureProblem) as problem:
        say(f"That isn't a public key Alankar can use: {problem}")
        return 1
    say(f"The key in {Path(key_file).name} has the number {key.number}.")
    say("Packs signed with it will be installed and used like Alankar's own. Only trust a key whose number its owner "
        "gave you themselves.")
    if ask is not None and not ask("Trust it?"):
        say("Nothing changed.")
        return 1
    folder = trusted_keys_folder()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{key.number}.pub").write_text(text, encoding="utf-8", newline="\n")
    say(f"Trusted: {folder / (key.number + '.pub')}")
    return 0


# --- making a pack ---------------------------------------------------------------------------------------------------

TEMPLATE = """[pack]
name = "{name}"
version = "1.0.0"
alankar = ">={major_minor}"
description = "what the pack is for, in one sentence"
licence = "Apache-2.0"
tests = []
"""


def make(folder: Path, say=print) -> Path:
    """Write the [[file]] list of a pack's folder into its pack.toml (keeping its [pack] table; one is started if
    there is none), then say how to sign it."""
    folder = Path(folder).resolve()
    manifest = folder / MANIFEST
    if not manifest.is_file():
        name = re.sub(r"[^a-z0-9_]", "_", folder.name.lower())
        major_minor = ".".join(alankar_version().split(".")[:2])
        manifest.write_text(TEMPLATE.format(name=name, major_minor=major_minor), encoding="utf-8", newline="\n")
        say(f"Started {manifest}: fill in its [pack] table, then run this again.")
    text = manifest.read_text(encoding="utf-8")
    head = text.split("[[file]]", 1)[0].rstrip() + "\n"
    about = tomllib.loads(head).get("pack", {})
    licence = about.get("licence", "")
    lines = [head]
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        name = path.relative_to(folder).as_posix()
        if name in (MANIFEST, SIGNATURE, RECORD):
            continue
        _safe_path(name)
        data = path.read_bytes()
        lines.append(f"\n[[file]]\npath = {_toml_text(name)}\nsize = {len(data)}\nsha256 = \"{_sha256(data)}\"\n"
                     f"licence = {_toml_text(licence)}\n")
    manifest.write_text("".join(lines), encoding="utf-8", newline="\n")
    read_manifest(manifest.read_bytes())
    stale = folder / SIGNATURE
    if stale.exists():
        stale.unlink()
        say(f"(its old signature was removed: {MANIFEST} changed)")
    say(f"Wrote {manifest}. Sign it with minisign:")
    say(f"    minisign -S -s <your secret key> -m \"{manifest}\"")
    say(f"then make the .alkpack: alankar pack zip \"{folder}\"")
    return manifest


def zip_pack(folder: Path, out: Path | None = None, say=print) -> Path:
    """Check a signed pack's folder, then zip it into NAME-VERSION.alkpack."""
    pack, signer = examine(folder)
    out = Path(out) if out else Path(folder).resolve().parent / f"{pack.name}-{pack.version}{SUFFIX}"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in [MANIFEST, SIGNATURE, *(f.path for f in pack.files)]:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (Path(folder) / name).read_bytes())
    say(f"Made {out} (signed by {signer}).")
    return out
