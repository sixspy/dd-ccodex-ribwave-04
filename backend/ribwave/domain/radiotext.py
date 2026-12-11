"""电台文本，组型 2A / 2B。

2A 的第三块和第四块共四个字符，段地址 0 到 15。
2B 的第三块必须回声节目识别，第四块只有两个字符。
块 2 低五位里，最高那一位是 A/B 翻转标记，低四位是段地址。
翻转标记一变，缓冲区整段作废，避免把上一遍文本和这一遍粘在一起。
"""

from __future__ import annotations

from ribwave.domain.charset import bytes_from_text, text_from_bytes, text_from_word, word_from_text
from ribwave.domain.models import RdsGroup


def text_fields(version: str, ab_flag: int, address: int, chars: str) -> dict:
    if version not in ("A", "B"):
        raise ValueError("电台文本只有 A 或 B")
    if address < 0 or address > 15:
        raise ValueError("电台文本段地址越界")
    width = 4 if version == "A" else 2
    if len(chars) != width:
        raise ValueError(f"{version} 组文本这段要 {width} 个字符")
    raw = bytes_from_text(chars)
    aux = ((ab_flag & 1) << 4) | (address & 0x0F)
    if version == "A":
        block_c = word_from_text(chars[:2])
        block_d = word_from_text(chars[2:])
    else:
        block_c = None
        block_d = word_from_text(chars)
    return {"aux": aux, "block_c": block_c, "block_d": block_d, "raw": raw}


def read_radiotext(group: RdsGroup) -> dict | None:
    if group.group_type != 2:
        return None
    ab_flag = (group.aux >> 4) & 1
    address = group.aux & 0x0F
    if group.version == "A":
        raw = bytes(
            (
                (group.blocks[2] >> 8) & 0xFF,
                group.blocks[2] & 0xFF,
                (group.blocks[3] >> 8) & 0xFF,
                group.blocks[3] & 0xFF,
            )
        )
        text, clean = text_from_bytes(raw)
    else:
        text, clean = text_from_word(group.blocks[3])
        raw = text.encode("ascii") if clean else b""
    return {
        "version": group.version,
        "ab_flag": ab_flag,
        "address": address,
        "text": text,
        "clean": clean,
        "width": 4 if group.version == "A" else 2,
        "hex": raw.hex() if raw else "",
    }


class RtBuffer:
    def __init__(self, version: str) -> None:
        self.version = version
        self.flag: int | None = None
        self.slots: dict[int, str] = {}

    def put(self, flag: int, address: int, text: str) -> None:
        if address < 0 or address > 15 or not text:
            return
        if self.flag is None or flag != self.flag:
            self.slots = {}
            self.flag = flag
        self.slots[address] = text

    def text(self) -> str:
        if not self.slots:
            return ""
        last = max(self.slots)
        raw = "".join(self.slots.get(index, "") for index in range(last + 1))
        if "\r" in raw:
            raw = raw.split("\r", 1)[0]
        return raw.rstrip()

    def as_dict(self) -> dict:
        return {"version": self.version, "flag": self.flag, "text": self.text(), "parts": len(self.slots)}
