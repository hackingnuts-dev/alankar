"""Runtime helpers for 'ask the AI "..."': a question sent to OpenRouter from inside a built program.

The program talks to the AI itself, over HTTPS with Windows' WinINet, so nothing else has to be installed.
Three settings of the computer it runs on (environment variables) say how:

    OPENROUTER_API_KEY    the OpenRouter key (needed)
    ALANKAR_AI_MODEL      which model to ask (otherwise a free one)
    ALANKAR_AI_ADDRESS    where to send the question (otherwise OpenRouter; tests use a server of their own)

The key is only ever sent to that address, in the Authorization header.
"""

from __future__ import annotations

from llvmlite import ir


from .emit import BOOL, Emit, I32, I64, I8, PTR
from .helpers import Runtime, _helper

INTERNET_FLAGS = 0x80000000 | 0x04000000  # always ask the server (RELOAD), and keep no copy (NO_CACHE_WRITE)
SECURE = 0x00800000                        # INTERNET_FLAG_SECURE: https
SCHEME_HTTPS = 4
HTTP_STATUS_CODE = 19 | 0x20000000         # HTTP_QUERY_STATUS_CODE, as a number
SERVICE_HTTP = 3
# URL_COMPONENTSA (64-bit Windows): where each part's pointer and length are kept
U_SIZE, U_SCHEME_LENGTH, U_SCHEME, U_HOST, U_HOST_LENGTH, U_PORT, U_PATH, U_PATH_LENGTH = 0, 16, 20, 24, 32, 36, 72, 80
URL_COMPONENTS_SIZE = 104


def _setting_or(e: Emit, name: str, otherwise: str) -> ir.Value:
    """An environment setting, or the text given if it isn't set (or is empty)."""
    found = e.outside("getenv", PTR, [PTR], e.text(name))
    missing = e.b.icmp_unsigned("==", found, ir.Constant(PTR, None))
    result = e.var(PTR, e.b.select(missing, e.text(otherwise), found))
    with e.when(e.b.not_(missing)):
        with e.when(e.b.icmp_unsigned("==", e.b.load(found, typ=I8), e.c(0, I8))):
            e.set(result, e.text(otherwise))
    return e.get(result)


def _copy(e: Emit, start: ir.Value, length: ir.Value) -> ir.Value:
    made = e.malloc(e.b.add(length, e.c(1)))
    e.outside("memcpy", PTR, [PTR, PTR, I64], made, start, length)
    e.store(e.c(0, I8), made, length, I8)
    return made


def _byte(e: Emit, text: ir.Value, at: ir.Value) -> ir.Value:
    return e.b.load(e.at(text, at, I8), typ=I8)


@_helper("alk_json_string_at", PTR, PTR)
def _json_string_at(rt: Runtime, fn: ir.Function) -> None:
    """The JSON string that starts at this " (its letters, with \\n, \\" and \\u0041 turned back into themselves)."""
    e = Emit(rt, fn)
    start = fn.args[0]
    length = e.outside("strlen", I64, [PTR], start)
    out = e.malloc(e.b.add(length, e.c(1)))  # decoding never makes it longer
    at, written, going = e.var(I64, 1), e.var(I64, 0), e.var(BOOL, 1)

    def put(letter: ir.Value) -> None:
        e.store(letter, out, e.get(written), I8)
        e.add_to(written)

    def hex_digit(letter: ir.Value) -> ir.Value:
        value = e.b.zext(letter, I64)
        digit = e.b.sub(value, e.c(ord("0")))
        lower = e.b.add(e.b.sub(e.b.or_(value, e.c(0x20)), e.c(ord("a"))), e.c(10))
        return e.b.select(e.b.icmp_unsigned("<=", value, e.c(ord("9"))), digit, lower)

    def four_hex(offset: ir.Value) -> ir.Value:
        number = e.c(0)
        for k in range(4):
            number = e.b.or_(e.b.shl(number, e.c(4)), hex_digit(_byte(e, start, e.b.add(offset, e.c(k)))))
        return number

    def utf8(code: ir.Value) -> None:
        with e.when(e.b.icmp_unsigned("<", code, e.c(0x80))):
            put(e.b.trunc(code, I8))
        with e.when(e.b.and_(e.b.icmp_unsigned(">=", code, e.c(0x80)), e.b.icmp_unsigned("<", code, e.c(0x800)))):
            put(e.b.trunc(e.b.or_(e.c(0xC0), e.b.lshr(code, e.c(6))), I8))
            put(e.b.trunc(e.b.or_(e.c(0x80), e.b.and_(code, e.c(0x3F))), I8))
        with e.when(e.b.and_(e.b.icmp_unsigned(">=", code, e.c(0x800)), e.b.icmp_unsigned("<", code, e.c(0x10000)))):
            put(e.b.trunc(e.b.or_(e.c(0xE0), e.b.lshr(code, e.c(12))), I8))
            put(e.b.trunc(e.b.or_(e.c(0x80), e.b.and_(e.b.lshr(code, e.c(6)), e.c(0x3F))), I8))
            put(e.b.trunc(e.b.or_(e.c(0x80), e.b.and_(code, e.c(0x3F))), I8))
        with e.when(e.b.icmp_unsigned(">=", code, e.c(0x10000))):
            put(e.b.trunc(e.b.or_(e.c(0xF0), e.b.lshr(code, e.c(18))), I8))
            put(e.b.trunc(e.b.or_(e.c(0x80), e.b.and_(e.b.lshr(code, e.c(12)), e.c(0x3F))), I8))
            put(e.b.trunc(e.b.or_(e.c(0x80), e.b.and_(e.b.lshr(code, e.c(6)), e.c(0x3F))), I8))
            put(e.b.trunc(e.b.or_(e.c(0x80), e.b.and_(code, e.c(0x3F))), I8))

    def step() -> None:
        letter = _byte(e, start, e.get(at))
        ends = e.b.or_(e.b.icmp_unsigned("==", letter, e.c(ord('"'), I8)), e.b.icmp_unsigned("==", letter, e.c(0, I8)))
        plain = e.b.icmp_unsigned("!=", letter, e.c(ord("\\"), I8))

        def finished() -> None:
            e.set(going, e.c(0, BOOL))

        def letter_itself() -> None:
            put(letter)
            e.add_to(at)

        def escaped() -> None:
            kind = _byte(e, start, e.b.add(e.get(at), e.c(1)))
            with e.when(e.b.icmp_unsigned("==", kind, e.c(0, I8))):  # a \ at the very end: stop
                e.set(going, e.c(0, BOOL))
            with e.when(e.b.icmp_unsigned("!=", kind, e.c(0, I8))):
                is_u = e.b.icmp_unsigned("==", kind, e.c(ord("u"), I8))

                def unicode() -> None:
                    code = e.var(I64, four_hex(e.b.add(e.get(at), e.c(2))))
                    e.add_to(at, 6)
                    high = e.b.and_(e.b.icmp_unsigned(">=", e.get(code), e.c(0xD800)),
                                    e.b.icmp_unsigned("<", e.get(code), e.c(0xDC00)))
                    pair = e.b.and_(high, e.b.icmp_unsigned("==", _byte(e, start, e.get(at)), e.c(ord("\\"), I8)))
                    with e.when(pair):  # 😀: one letter in two halves
                        low = four_hex(e.b.add(e.get(at), e.c(2)))
                        e.set(code, e.b.add(e.c(0x10000), e.b.or_(
                            e.b.shl(e.b.sub(e.get(code), e.c(0xD800)), e.c(10)), e.b.sub(low, e.c(0xDC00)))))
                        e.add_to(at, 6)
                    utf8(e.get(code))

                def simple() -> None:
                    table = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}
                    meant = e.b.zext(kind, I64)
                    for written_as, means in table.items():
                        meant = e.b.select(e.b.icmp_unsigned("==", kind, e.c(ord(written_as), I8)),
                                           e.c(ord(means)), meant)
                    put(e.b.trunc(meant, I8))  # \" \\ \/ are the letter itself
                    e.add_to(at, 2)

                e.choose(is_u, unicode, simple)

        e.choose(ends, finished, lambda: e.choose(plain, letter_itself, escaped))

    e.loop(lambda: e.get(going), step)
    e.store(e.c(0, I8), out, e.get(written), I8)
    e.ret(out)


def _value_of_key(e: Emit, text: ir.Value, key: str) -> ir.Value:
    """Where the string value of the first "key" in this JSON starts (its opening "), or null."""
    found = e.var(PTR, e.outside("strstr", PTR, [PTR, PTR], text, e.text(f'"{key}"')))
    result = e.var(PTR, ir.Constant(PTR, None))
    with e.when(e.b.icmp_unsigned("!=", e.get(found), ir.Constant(PTR, None))):
        at = e.var(I64, len(key) + 2)
        space_or_colon = lambda: e.b.or_(
            e.b.icmp_unsigned("==", _byte(e, e.get(found), e.get(at)), e.c(ord(":"), I8)),
            e.b.or_(e.b.icmp_unsigned("==", _byte(e, e.get(found), e.get(at)), e.c(ord(" "), I8)),
                    e.b.or_(e.b.icmp_unsigned("==", _byte(e, e.get(found), e.get(at)), e.c(ord("\n"), I8)),
                            e.b.icmp_unsigned("==", _byte(e, e.get(found), e.get(at)), e.c(ord("\r"), I8)))))
        e.loop(space_or_colon, lambda: e.add_to(at))
        with e.when(e.b.icmp_unsigned("==", _byte(e, e.get(found), e.get(at)), e.c(ord('"'), I8))):
            e.set(result, e.at(e.get(found), e.get(at), I8))
    return e.get(result)


def _ask_over_wininet(e: Emit, address, headers, body):
    """Send the question with WinINet: (its answer's code, as a variable; its text)."""
    null = ir.Constant(PTR, None)
    strlen = lambda t: e.outside("strlen", I64, [PTR], t)
    # where it is sent
    parts = e.outside("calloc", PTR, [I64, I64], e.c(1), e.c(URL_COMPONENTS_SIZE))
    for offset, value in ((U_SIZE, URL_COMPONENTS_SIZE), (U_SCHEME_LENGTH, 1), (U_HOST_LENGTH, 1),
                          (U_PATH_LENGTH, 1)):
        e.b.store(e.c(value, I32), e.at(parts, offset, I8))
    cracked = e.outside("InternetCrackUrlA", I32, [PTR, I32, I32, PTR], address, e.c(0, I32), e.c(0, I32), parts)
    with e.when(e.b.icmp_signed("==", cracked, e.c(0, I32))):
        e.fail(e.format("I can't ask the AI at '%s': that isn't a web address.", address, size=4200))
        e.ret(e.text(""))
    field = lambda offset, kind: e.b.load(e.at(parts, offset, I8), typ=kind)
    host = _copy(e, field(U_HOST, PTR), e.b.zext(field(U_HOST_LENGTH, I32), I64))
    path = _copy(e, field(U_PATH, PTR), e.b.zext(field(U_PATH_LENGTH, I32), I64))
    port = field(U_PORT, ir.IntType(16))
    secure = e.b.icmp_signed("==", field(U_SCHEME, I32), e.c(SCHEME_HTTPS, I32))
    flags = e.b.or_(e.c(INTERNET_FLAGS, I32), e.b.select(secure, e.c(SECURE, I32), e.c(0, I32)))

    session = e.outside("InternetOpenA", PTR, [PTR, I32, PTR, PTR, I32], e.text("Alankar"), e.c(0, I32), null, null,
                        e.c(0, I32))
    connection = e.outside("InternetConnectA", PTR, [PTR, PTR, ir.IntType(16), PTR, PTR, I32, I32, I64],
                           session, host, port, null, null, e.c(SERVICE_HTTP, I32), e.c(0, I32), e.c(0))
    request = e.outside("HttpOpenRequestA", PTR, [PTR, PTR, PTR, PTR, PTR, PTR, I32, I64],
                        connection, e.text("POST"), path, null, null, null, flags, e.c(0))
    sent = e.var(I32, 0)
    with e.when(e.b.icmp_unsigned("!=", request, null)):
        e.set(sent, e.outside("HttpSendRequestA", I32, [PTR, PTR, I32, PTR, I32], request, headers,
                              e.c(-1, I32), body, e.b.trunc(strlen(body), I32)))

    def close() -> None:
        for handle in (request, connection, session):
            with e.when(e.b.icmp_unsigned("!=", handle, null)):
                e.outside("InternetCloseHandle", I32, [PTR], handle)

    with e.when(e.b.icmp_signed("==", e.get(sent), e.c(0, I32))):
        close()
        e.fail(e.text("I couldn't reach the AI: there was no answer. Check the internet connection."))
        e.ret(e.text(""))
    status, size = e.var(I32, 0), e.var(I32, 4)
    e.outside("HttpQueryInfoA", I32, [PTR, I32, PTR, PTR, PTR], request, e.c(HTTP_STATUS_CODE, I32), status, size,
              null)

    # the whole answer
    room, used, got = e.var(I64, 8192), e.var(I64, 0), e.var(I32, 1)
    reply = e.var(PTR, e.malloc(8192))
    worked = e.var(I32, 1)

    def read() -> None:
        with e.when(e.b.icmp_unsigned("<", e.b.sub(e.get(room), e.get(used)), e.c(4097))):
            e.set(room, e.b.mul(e.get(room), e.c(2)))
            e.set(reply, e.outside("realloc", PTR, [PTR, I64], e.get(reply), e.get(room)))
        e.set(worked, e.outside("InternetReadFile", I32, [PTR, PTR, I32, PTR], request,
                                e.at(e.get(reply), e.get(used), I8), e.c(4096, I32), got))
        e.add_to(used, e.b.zext(e.get(got), I64))

    e.loop(lambda: e.b.and_(e.b.icmp_signed("!=", e.get(worked), e.c(0, I32)),
                            e.b.icmp_signed(">", e.get(got), e.c(0, I32))), read)
    close()
    e.store(e.c(0, I8), e.get(reply), e.get(used), I8)
    text = e.get(reply)
    return status, text

def _ask_over_https(rt: Runtime, e: Emit, address, headers, body):
    """Send the question with Alankar's own HTTPS client (programs for Linux: alankar/bridges/internet)."""
    null = ir.Constant(PTR, None)
    code, reply = e.var(I64, 0), e.var(PTR, null)
    request = rt.c_function("alk_net_request", I32, [PTR, PTR, PTR, PTR, PTR, PTR])
    failed = e.b.call(request, [e.text("POST"), address, headers, body, code, reply])
    with e.when(e.b.icmp_signed("!=", failed, e.c(0, I32))):
        e.fail(e.format("I couldn't reach the AI: %s.", e.get(reply), size=1200))
        e.ret(e.text(""))
    status = e.var(I32, 0)
    e.set(status, e.b.trunc(e.get(code), I32))
    return status, e.get(reply)


@_helper("alk_ask_ai", PTR, PTR)
def _ask_ai(rt: Runtime, fn: ir.Function) -> None:
    """The AI's answer to a question (see the top of this file). Anything that goes wrong: fail."""
    e = Emit(rt, fn)
    question = fn.args[0]
    from ..ai.openrouter import FREE_MODEL, KEY_VARIABLE, URL  # here, not at the top: alankar.ai uses the compiler
    null = ir.Constant(PTR, None)
    key = _setting_or(e, KEY_VARIABLE, "")
    with e.when(e.b.icmp_unsigned("==", e.b.load(key, typ=I8), e.c(0, I8))):
        e.fail(e.text(f"I can't find an OpenRouter key to ask the AI with. Put it in the {KEY_VARIABLE} setting "
                      f"(an environment variable), then run the program again."))
        e.ret(e.text(""))
    model = _setting_or(e, "ALANKAR_AI_MODEL", FREE_MODEL)
    address = _setting_or(e, "ALANKAR_AI_ADDRESS", URL)

    # what is sent: the question as JSON, and the key in the headers
    asked, named = e.helper("alk_json_text", question), e.helper("alk_json_text", model)
    strlen = lambda t: e.outside("strlen", I64, [PTR], t)
    body = e.malloc(e.b.add(e.b.add(strlen(asked), strlen(named)), e.c(128)))
    e.outside("sprintf", I32, [PTR, PTR], body,
              e.text('{"model":%s,"messages":[{"role":"user","content":%s}]}'), named, asked, var_arg=True)
    headers = e.malloc(e.b.add(strlen(key), e.c(160)))
    e.outside("sprintf", I32, [PTR, PTR], headers,
              e.text("Content-Type: application/json\r\nAuthorization: Bearer %s\r\nX-Title: Alankar\r\n"), key,
              var_arg=True)

    if rt.target == "linux":
        status, text = _ask_over_https(rt, e, address, headers, body)
    else:
        status, text = _ask_over_wininet(e, address, headers, body)

    # a refusal: say why, in the service's own words when it gives them
    reason = _value_of_key(e, text, "message")
    said = e.var(PTR, e.text("no reason was given"))
    with e.when(e.b.icmp_unsigned("!=", reason, null)):
        e.set(said, e.helper("alk_json_string_at", reason))
    with e.when(e.b.icmp_signed("==", e.get(status), e.c(401, I32))):
        e.fail(e.text(f"The AI service didn't accept the key in {KEY_VARIABLE}. Check it is correct."))
        e.ret(e.text(""))
    with e.when(e.b.icmp_signed(">=", e.get(status), e.c(400, I32))):
        e.fail(e.format("The AI couldn't answer (code %d): %s", e.get(status), e.get(said), size=8400))
        e.ret(e.text(""))
    content = _value_of_key(e, text, "content")
    with e.when(e.b.icmp_unsigned("==", content, null)):
        e.fail(e.format("The AI couldn't answer: %s", e.get(said), size=8400))
        e.ret(e.text(""))
    answer = e.var(PTR, e.helper("alk_json_string_at", content))
    # some models write out their thinking first, in <think> ... </think>
    thought = e.outside("strstr", PTR, [PTR, PTR], e.get(answer), e.text("</think>"))
    with e.when(e.b.icmp_unsigned("!=", thought, null)):
        e.set(answer, e.at(thought, 8, I8))
    e.ret(e.helper("alk_trim", e.get(answer)))
