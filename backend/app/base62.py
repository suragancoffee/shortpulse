import secrets
import string

ALPHABET = string.digits + string.ascii_letters  # 0-9 a-z A-Z
BASE = len(ALPHABET)
_INDEX = {c: i for i, c in enumerate(ALPHABET)}
CODE_LENGTH = 7  # 62^7 ≈ 3.5 trillion codes


def encode(n: int) -> str:
    if n < 0:
        raise ValueError("n must be non-negative")
    if n == 0:
        return ALPHABET[0]
    out = []
    while n:
        n, r = divmod(n, BASE)
        out.append(ALPHABET[r])
    return "".join(reversed(out))


def decode(s: str) -> int:
    n = 0
    for c in s:
        n = n * BASE + _INDEX[c]
    return n


def random_code(length: int = CODE_LENGTH) -> str:
    """Non-sequential (not enumerable) code. Uniqueness is guaranteed by the DB constraint + retry."""
    return encode(secrets.randbelow(BASE**length)).rjust(length, ALPHABET[0])
