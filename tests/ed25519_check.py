"""Ed25519 and Ed25519ph signature checking, written from RFC 8032 (section 5.1 and its reference code) in plain
Python, so the security pillar's signatures are checked by code that shares nothing with libsodium. Slow (pure
Python), so only for tests."""

import hashlib

p = 2**255 - 19
q = 2**252 + 27742317777372353535851937790883648493
d = -121665 * pow(121666, p - 2, p) % p
I = pow(2, (p - 1) // 4, p)


def _recover_x(y, sign):
    x2 = (y * y - 1) * pow(d * y * y + 1, p - 2, p)
    x = pow(x2, (p + 3) // 8, p)
    if (x * x - x2) % p:
        x = x * I % p
    if (x * x - x2) % p:
        return None
    if x & 1 != sign:
        x = p - x
    return x


def _add(P, Q):
    X1, Y1, Z1, T1 = P
    X2, Y2, Z2, T2 = Q
    A = (Y1 - X1) * (Y2 - X2) % p
    B = (Y1 + X1) * (Y2 + X2) % p
    C = T1 * 2 * d * T2 % p
    D = Z1 * 2 * Z2 % p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % p, G * H % p, F * G % p, E * H % p)


def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _equal(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % p == 0


def _decompress(b):
    y = int.from_bytes(b, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    return None if x is None else (x, y, 1, x * y % p)


_GY = 4 * pow(5, p - 2, p) % p
_G = (_recover_x(_GY, 0), _GY, 1, _recover_x(_GY, 0) * _GY % p)


def _verify(public: bytes, signature: bytes, prefix: bytes, message: bytes) -> bool:
    A, R = _decompress(public), _decompress(signature[:32])
    s = int.from_bytes(signature[32:], "little")
    if A is None or R is None or s >= q:
        return False
    h = int.from_bytes(hashlib.sha512(prefix + signature[:32] + public + message).digest(), "little") % q
    return _equal(_mul(s, _G), _add(R, _mul(h, A)))


def verify(public: bytes, message: bytes, signature: bytes) -> bool:
    """Plain Ed25519 (RFC 8032, 5.1.7)."""
    return _verify(public, signature, b"", message)


def verify_prehashed(public: bytes, message: bytes, signature: bytes) -> bool:
    """Ed25519ph (RFC 8032, 5.1: the message's SHA-512 signed, with dom2(1, ""))."""
    return _verify(public, signature, b"SigEd25519 no Ed25519 collisions\x01\x00", hashlib.sha512(message).digest())
