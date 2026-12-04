"""Reading the security and encryption pillar's values and sentences (alankar/bridges/security/pillar.py).

Values:
    encrypt X with the password P          encrypt X for PUBLIC            (text)
    decrypt X with the password P          decrypt X with KEY              (text)
    a new key pair                         the public key of KEY           the private key from F with the password P
    sign X with KEY                        sign the file F with KEY        (a signature, as text)
    the signature S of X checks out with PUBLIC          the signature S of the file F checks out with PUBLIC
    the SHA-256 of X                       the SHA-256 of the file F       (also SHA-512, SHA-1 and MD5)
    protect X for storing                  the password X matches STORED
    a random key of N bytes                a random password of N letters

A value that starts with an ordinary word (encrypt, decrypt, sign, protect) is only read as the pillar's when the
rest fits, so a name such as 'sign' still works ('sign is 1', 'show sign').

Sentences (patterns/core.patterns: 'encrypting', 'keysaving'):
    encrypt the file F with the password P (to G)        decrypt the file F with the password P (to G)
    encrypt the file F for PUBLIC (to G)                 decrypt the file F with KEY (to G)
    save KEY to F with the password P
"""

from __future__ import annotations

from .lexer import SourceLine, TokenKind
from .tree import NumberLiteral, SecurityStep, SecurityValue, TextLiteral


def _file(parser):
    """After 'the file': notes.txt (as written), or a value."""
    return parser.file_name()


def _rest(parser):
    """A value at the end of one of the pillar's values: everything up to 'is', 'and', ... (not 'joined with',
    which brackets make clear: '(a joined with b)')."""
    return parser.sum()


def security_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    from ..bridges.security.pillar import HASHES
    line = parser.line
    word = parser.word()
    if word == "a":
        if parser.at("a", "new", "key", "pair"):
            parser.i += 4
            return SecurityValue(line, "key pair", span=parser.span(start))
        if parser.at("a", "random", "key", "of"):
            parser.i += 4
            size = parser.sum()
            parser.expect("bytes") if not parser.at("byte") else parser.expect("byte")
            return SecurityValue(line, "random key", [size], span=parser.span(start))
        if parser.at("a", "random", "password", "of"):
            parser.i += 4
            size = parser.sum()
            parser.expect("letters") if not parser.at("characters") else parser.expect("characters")
            return SecurityValue(line, "random password", [size], span=parser.span(start))
        return None
    if word == "the":
        name = parser.word(1)
        if name in HASHES and parser.word(2) == "of":
            parser.i += 3
            which = NumberLiteral(line, HASHES[name], span=parser.span(start))
            which.hash_name = name
            if parser.at("the", "file"):
                parser.i += 2
                return SecurityValue(line, "hash file", [_file(parser), which], span=parser.span(start))
            return SecurityValue(line, "hash", [_rest(parser), which], span=parser.span(start))
        if parser.at("the", "public", "key", "of"):
            parser.i += 4
            return SecurityValue(line, "public key", [_rest(parser)], span=parser.span(start))
        if parser.at("the", "private", "key", "from"):
            parser.i += 4
            file = _file(parser)
            parser.expect("with", "the", "password")
            return SecurityValue(line, "load key", [file, _rest(parser)], span=parser.span(start))
        if parser.at("the", "signature") and parser.i + 2 < len(parser.tokens):
            saved = parser.i
            parser.i += 2
            signature = parser.sum()
            if not parser.at("of"):
                parser.i = saved
                return None
            parser.i += 1
            op = "check"
            if parser.at("the", "file"):
                parser.i += 2
                op = "check file"
                signed = _file(parser)
            else:
                signed = parser.sum()
            parser.expect("checks", "out", "with")
            return SecurityValue(line, op, [signature, signed, _rest(parser)], span=parser.span(start))
        if parser.at("the", "password") and parser.i + 2 < len(parser.tokens):
            saved = parser.i
            parser.i += 2
            password = parser.sum()
            if not parser.at("matches"):
                parser.i = saved
                return None
            parser.i += 1
            return SecurityValue(line, "matches", [password, _rest(parser)], span=parser.span(start))
        return None
    if word in ("encrypt", "decrypt", "sign", "protect") and parser.i + 1 < len(parser.tokens):
        saved = parser.i
        parser.i += 1
        if word == "sign" and parser.at("the", "file"):
            parser.i += 2
            signed = _file(parser)
            parser.expect("with")
            return SecurityValue(line, "sign file", [signed, _rest(parser)], span=parser.span(start))
        parser.in_solutions += 1  # ('"hi" for ravi' and 'p for storing' are not a table's value for a key)
        try:
            value = parser.sum()
        except Exception:  # (not the pillar's: 'sign' is a name, say)
            parser.i = saved
            return None
        finally:
            parser.in_solutions -= 1
        if word == "protect":
            if not parser.at("for", "storing"):
                parser.i = saved
                return None
            parser.i += 2
            return SecurityValue(line, "protect", [value], span=parser.span(start))
        if word == "encrypt" and parser.at("for"):
            parser.i += 1
            return SecurityValue(line, "encrypt for", [value, _rest(parser)], span=parser.span(start))
        if not parser.at("with"):
            parser.i = saved
            return None
        parser.i += 1
        if word in ("encrypt", "decrypt") and parser.at("the", "password"):
            parser.i += 2
            return SecurityValue(line, word, [value, _rest(parser)], span=parser.span(start))
        if word == "encrypt":
            parser.expect("the", "password")
        op = "sign" if word == "sign" else "decrypt with key"
        return SecurityValue(line, op, [value, _rest(parser)], span=parser.span(start))
    return None


# --- the sentences ------------------------------------------------------------------------------------------------

def build_encrypting(line: SourceLine, captured, patterns) -> SecurityStep:
    """encrypt the file F with the password P (to G), encrypt the file F for PUBLIC (to G), decrypt the file F with
    the password P (to G), decrypt the file F with KEY (to G)."""
    from .matcher import read_file_name
    from .values import read_value
    words = [t.value for t in line.tokens if t.kind is TokenKind.WORD]
    encrypting = words[0] == "encrypt"
    file = read_file_name(captured["file"], line)
    to = (read_file_name(captured["file2"], line) if "file2" in captured
          else TextLiteral(line, "", span=line.tokens[0].span))
    value = read_value(captured["value"], line)
    by_password = "password" in captured.get("how", ()) or _says_password(line)
    if encrypting:
        op = "encrypt file" if by_password else "encrypt file for"
    else:
        op = "decrypt file" if by_password else "decrypt file with key"
    return SecurityStep(line, op, [file, value, to])


def _says_password(line: SourceLine) -> bool:
    """'... with the password ...' (not '... with keys's private key')."""
    tokens = [t for t in line.tokens if t.kind is TokenKind.WORD]
    for i in range(len(tokens) - 2):
        if [t.value for t in tokens[i:i + 3]] == ["with", "the", "password"]:
            return True
    return False


def build_saving_key(line: SourceLine, captured, patterns) -> SecurityStep:
    """save KEY to F with the password P."""
    from .matcher import read_file_name
    from .values import read_value
    return SecurityStep(line, "save key", [read_value(captured["value"], line),
                                           read_file_name(captured["file"], line),
                                           read_value(captured["value2"], line)])


BUILDERS = {"encrypting": build_encrypting, "keysaving": build_saving_key}
