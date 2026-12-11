"""把四段节目名按地址拼回八个字符。

0A/0B 每组只带两个字符，地址在块 2 的最低两位。缺段用间隔号占位，
方便值机看出哪一段还没到，而不是把缺口挤掉装成已经齐了。
"""

from __future__ import annotations


class PsBuffer:
    def __init__(self) -> None:
        self.slots: dict[int, str | None] = {0: None, 1: None, 2: None, 3: None}

    def put(self, address: int, pair: str) -> None:
        if address not in self.slots:
            return
        if len(pair) != 2:
            return
        self.slots[address] = pair

    def missing(self) -> list[int]:
        return [index for index in range(4) if self.slots[index] is None]

    def complete(self) -> bool:
        return not self.missing()

    def text(self) -> str:
        parts = [(self.slots[index] if self.slots[index] is not None else "··") for index in range(4)]
        joined = "".join(parts)
        if self.complete():
            return joined.rstrip()
        return joined

    def as_dict(self) -> dict:
        return {
            "text": self.text(),
            "complete": self.complete(),
            "missing": self.missing(),
            "slots": [self.slots[index] for index in range(4)],
        }
