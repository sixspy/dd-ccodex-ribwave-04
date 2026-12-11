"""RDS 块校验字，以及 UECP 帧上的 CRC-16。

每个 RDS 块 26 位：高 16 位是信息字，低 10 位是校验字。
生成多项式取 IEC 62106：

    g(x) = x^10 + x^8 + x^7 + x^5 + x^4 + x^3 + 1

整数 0x5B9。偏移字按块位异或进校验字，因此完好块的综合征
恰好等于该块的偏移，而不是 0。

    A   0x0FC
    B   0x198
    C   0x168
    C'  0x350    组型 B 的第三块用这个偏移
    D   0x1B4

单比特翻转能由综合征差分定位，定位只作为预览提示。
综合征对不上预期偏移时，这一组不能进播出槽。

UECP 使用 CRC-16/CCITT：多项式 0x1021，初值 0xFFFF，
高位先入，覆盖从地址到报文末尾的字节，不含起始和停止标记。
"""

from __future__ import annotations


class RdsCheckword:
    POLY = 0x5B9
    OFFSETS = {
        "A": 0x0FC,
        "B": 0x198,
        "C": 0x168,
        "C'": 0x350,
        "D": 0x1B4,
    }

    def feed(self, reg: int, bit: int) -> int:
        reg = ((reg << 1) | (bit & 1)) & 0x7FF
        if reg & 0x400:
            reg ^= self.POLY
        return reg

    def syndrome(self, block26: int, nbits: int = 26) -> int:
        reg = 0
        for shift in range(nbits - 1, -1, -1):
            reg = self.feed(reg, (block26 >> shift) & 1)
        return reg & 0x3FF

    def remainder(self, info16: int) -> int:
        reg = 0
        for shift in range(15, -1, -1):
            reg = self.feed(reg, (info16 >> shift) & 1)
        for _ in range(10):
            reg = self.feed(reg, 0)
        return reg & 0x3FF

    def block_name(self, index: int, version: str) -> str:
        if index == 0:
            return "A"
        if index == 1:
            return "B"
        if index == 2:
            return "C'" if version == "B" else "C"
        if index == 3:
            return "D"
        raise IndexError(index)

    def offset_for(self, name: str) -> int:
        try:
            return self.OFFSETS[name]
        except KeyError as exc:
            raise KeyError(f"没有名为 {name} 的块偏移") from exc

    def checkword(self, info16: int, name: str) -> int:
        return (self.remainder(info16 & 0xFFFF) ^ self.offset_for(name)) & 0x3FF

    def encode_block(self, info16: int, name: str) -> int:
        info = info16 & 0xFFFF
        return (info << 10) | self.checkword(info, name)

    def split_block(self, block26: int) -> tuple[int, int]:
        return (block26 >> 10) & 0xFFFF, block26 & 0x3FF

    def bit_table(self) -> dict[int, int]:
        cached = getattr(self.__class__, "_bit_table", None)
        if cached is not None:
            return cached
        table: dict[int, int] = {}
        for index in range(26):
            table[self.syndrome(1 << (25 - index))] = index
        if len(table) != 26 or 0 in table:
            raise RuntimeError("RDS 单比特综合征不唯一，多项式或移位方向有误")
        self.__class__._bit_table = table
        return table

    def error_bit(self, block26: int, expected: int) -> int | None:
        delta = self.syndrome(block26) ^ (expected & 0x3FF)
        if delta == 0:
            return None
        return self.bit_table().get(delta)

    def judge(self, info16: int, check10: int, name: str, version: str, index: int) -> "BlockJudge":
        expected = self.offset_for(name)
        block26 = ((info16 & 0xFFFF) << 10) | (check10 & 0x3FF)
        syn = self.syndrome(block26)
        clash = False
        if index == 2 and syn != expected:
            other_name = "C" if version == "B" else "C'"
            if syn == self.offset_for(other_name):
                clash = True
        return BlockJudge(
            name=name,
            info=info16 & 0xFFFF,
            check=check10 & 0x3FF,
            syndrome=syn,
            expected=expected,
            ok=syn == expected,
            error_bit=None if syn == expected else self.error_bit(block26, expected),
            clash=clash,
        )


class BlockJudge:
    """校验类返回的中间结果，编解码再收成 BlockReport。"""

    def __init__(
        self,
        name: str,
        info: int,
        check: int,
        syndrome: int,
        expected: int,
        ok: bool,
        error_bit: int | None,
        clash: bool,
    ) -> None:
        self.name = name
        self.info = info
        self.check = check
        self.syndrome = syndrome
        self.expected = expected
        self.ok = ok
        self.error_bit = error_bit
        self.clash = clash


class UecpCrc16:
    """UECP 帧校验。高位先入，多项式 0x1021，初值 0xFFFF。"""

    POLY = 0x1021
    INIT = 0xFFFF

    def compute(self, payload: bytes) -> int:
        crc = self.INIT
        for byte in payload:
            crc ^= (byte & 0xFF) << 8
            for _ in range(8):
                if crc & 0x8000:
                    crc = ((crc << 1) ^ self.POLY) & 0xFFFF
                else:
                    crc = (crc << 1) & 0xFFFF
        return crc & 0xFFFF

    def attach(self, payload: bytes) -> bytes:
        crc = self.compute(payload)
        return payload + bytes(((crc >> 8) & 0xFF, crc & 0xFF))

    def matches(self, payload: bytes, claimed: int) -> bool:
        return self.compute(payload) == (claimed & 0xFFFF)
