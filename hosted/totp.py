"""Time-based one-time codes (RFC 6238, SHA-1, 6 digits, 30 seconds)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time

STEP = 30


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, counter: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def matching_counter(secret: str, code: str, after: int, now: float | None = None) -> int | None:
    """Return the time step of a valid code, or None. A step at or before `after` was used."""
    current = int((time.time() if now is None else now) // STEP)
    code = code.replace(" ", "")
    if not code.isascii():  # compare_digest raises on other characters
        return None
    for counter in (current - 1, current, current + 1):
        if counter > after and hmac.compare_digest(code_at(secret, counter), code):
            return counter
    return None
