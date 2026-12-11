"""台内基本字符集。

作曲台只收可印 ASCII。0x0D 在电台文本里当作结束符，节目名两字节段不允许它出现。
其余控制字节和 0x7F 以上的国家扩展集，这一版台子直接判成读不断，不猜字形。
"""

from __future__ import annotations


def word_from_text(text: str) -> int:
    if len(text) != 2:
        raise ValueError("一段节目名必须正好两个字符")
    raw = text.encode("ascii")
    if any(byte < 0x20 or byte > 0x7E for byte in raw):
        raise ValueError("节目名超出台内基本字符集")
    return (raw[0] << 8) | raw[1]


def text_from_word(word: int) -> tuple[str, bool]:
    raw = bytes(((word >> 8) & 0xFF, word & 0xFF))
    if any(byte < 0x20 or byte > 0x7E for byte in raw):
        return "", False
    return raw.decode("ascii"), True


def text_from_bytes(raw: bytes) -> tuple[str, bool]:
    glyphs: list[str] = []
    for byte in raw:
        if byte == 0x0D:
            break
        if byte < 0x20 or byte > 0x7E:
            return "", False
        glyphs.append(chr(byte))
    return "".join(glyphs), True


def bytes_from_text(text: str) -> bytes:
    raw = text.encode("ascii")
    if any(byte < 0x20 or byte > 0x7E for byte in raw):
        raise ValueError("文本超出台内基本字符集")
    return raw
