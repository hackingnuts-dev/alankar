"""The security and encryption pillar's bridge: encryption, key pairs, signatures, fingerprints, stored passwords and
random secrets, through libsodium, built into the program.

    security_bridge.c   the bridge itself, built once into security_bridge.obj against libsodium's headers

libsodium (ISC licence, pinned in alankar/toolchain/security.toml; 'alankar install security' gets it) is linked in
as a static library, so a program that uses the pillar is still one .exe. MD5 and SHA-1, which are only there to
check old files against old fingerprints, come from Windows' own cryptography (bcrypt.dll): libsodium has neither,
because both are broken.
"""

from __future__ import annotations

from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "security_bridge.c"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/DSODIUM_STATIC=1", "/GS-"]
SYSTEM_LIBRARIES = ["bcrypt.lib", "advapi32.lib"]


class SodiumMissing(BuildError):
    pillar = "security"   # (what 'alankar install' gets it with: offered when a program needs it)


def sodium() -> Path:
    from ...tools.install import sodium_folder, sodium_installed
    if not sodium_installed():
        raise SodiumMissing("This program uses encryption, signatures or stored passwords, through libsodium, which "
                            "isn't installed yet. Run 'alankar install security' (it says how big the download is "
                            "and asks first).")
    return sodium_folder()


def sodium_library() -> Path:
    from ...tools.install import sodium_library as library
    sodium()  # (says how to install it, if it isn't)
    return library()


def bridge_object() -> Path:
    """security_bridge.obj, built (once) from security_bridge.c against libsodium's headers."""
    from ..build import compile_once
    folder = sodium()
    return compile_once(BRIDGE, [*FLAGS, f"/I{folder / 'include'}"],
                        fingerprint_extra=(folder / "include" / "sodium" / "version.h").read_text())


def link_inputs() -> list:
    """What a program that uses the pillar is linked with."""
    return [bridge_object(), sodium_library(), *SYSTEM_LIBRARIES]


def sodium_for_linux() -> Path:
    from ...platforms import on_linux
    from ...tools.install import (_build_sodium_for_linux, build_for_glibc_if_needed, sodium_linux_folder,
                                  sodium_linux_installed, sodium_source_download)
    if not build_for_glibc_if_needed(sodium_linux_installed, sodium_source_download(), _build_sodium_for_linux):
        how = "'alankar install security'" if on_linux() else "'alankar install security-for-linux'"
        raise SodiumMissing(f"This program uses encryption, signatures or stored passwords, through libsodium, which "
                            f"isn't built for Linux yet. Run {how} (it says how big the download is and asks "
                            f"first).")
    return sodium_linux_folder()


def linux_inputs() -> list:
    """security_bridge.c and libsodium, built for Linux by Zig (MD5 and SHA-1 from old_hashes.h there)."""
    from ..linux import compile_bridge
    folder = sodium_for_linux()
    bridge = compile_bridge(BRIDGE, flags=["-DSODIUM_STATIC=1", f"-I{folder / 'include'}", f"-I{HERE}"],
                            parts=[HERE / "old_hashes.h", folder / "include" / "sodium" / "version.h"])
    return [bridge, folder / "lib" / "libsodium.a"]


SEALED = HERE / "sealed_records.c"


def sealed_linux_inputs(already_linked: bool = False) -> list:
    """sealed_records.c built for Linux by Zig (and libsodium, once)."""
    from ..linux import compile_bridge
    folder = sodium_for_linux()
    sealed = compile_bridge(SEALED, flags=["-DSODIUM_STATIC=1", f"-I{folder / 'include'}"],
                            parts=[folder / "include" / "sodium" / "version.h"])
    return [sealed] + ([] if already_linked else [folder / "lib" / "libsodium.a"])


def sealed_object() -> Path:
    """sealed_records.obj: records kept encrypted (for the database bridge's file)."""
    from ..build import compile_once
    folder = sodium()
    return compile_once(SEALED, [*FLAGS, f"/I{folder / 'include'}"],
                        fingerprint_extra=(folder / "include" / "sodium" / "version.h").read_text())


def sealed_inputs(already_linked: bool = False) -> list:
    """What a program whose records are kept encrypted is linked with (libsodium only once, if it uses the pillar
    too)."""
    return [sealed_object()] + ([] if already_linked else [sodium_library(), *SYSTEM_LIBRARIES])
