"""值机口令用 PBKDF2-HMAC-SHA256。散列串里带着迭代次数和盐，校验时不看当前配置。"""

from __future__ import annotations

import hashlib
import hmac
import secrets


def hash_pin(pin: str, rounds: int) -> str:
    if rounds < 200:
        raise ValueError("迭代次数太低")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, rounds)
    return f"pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}"


def verify_pin(pin: str, stored: str) -> bool:
    try:
        algo, rounds_text, salt_hex, digest_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        rounds = int(rounds_text)
        salt = bytes.fromhex(salt_hex)
        expect = bytes.fromhex(digest_hex)
    except (TypeError, ValueError):
        return False
    if rounds < 1 or not salt or not expect:
        return False
    got = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(got, expect)
