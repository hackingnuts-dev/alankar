"""Alankar's own HTTPS requests check certificates the way the operating system does (alankar/https_trust.py): on a
fresh Windows, Python's own check failed for GitHub until Windows had fetched its root (the clean VM, 2026-12-11)."""

import re
import ssl
from pathlib import Path

import truststore

from alankar.https_trust import https_context

ROOT = Path(__file__).resolve().parents[1]


def test_the_context_is_the_systems_own_check_and_always_checks():
    context = https_context()
    assert isinstance(context, truststore.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


def test_every_https_request_of_alankars_own_uses_it():
    """'alankar upgrade', pillar downloads and Ask AI's providers: no urlopen without the context."""
    for name in ("alankar/tools/upgrade.py", "alankar/tools/install.py", "alankar/ai/providers.py",
                 "alankar/ai/openrouter.py"):
        text = (ROOT / name).read_text(encoding="utf-8")
        calls = re.findall(r"urlopen\([^\n]*", text)
        assert calls and all("context=https_context()" in call for call in calls), (name, calls)
