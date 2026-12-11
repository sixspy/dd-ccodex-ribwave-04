"""交替频率码。

调频码 1 到 204 对应 87.6 MHz 到 107.9 MHz，步进 0.1。
205 是填充，224 表示没有交替频率，225 到 249 声明后面有几条，
250 表示下一条改用中波码。206 到 223 以及 251 以上不能上播出槽。
"""

from __future__ import annotations

FM_MIN = 1
FM_MAX = 204
FILLER = 205
NO_AF = 224
COUNT_MIN = 225
COUNT_MAX = 249
AM_FOLLOWS = 250
BAND_LOW = 87.6
BAND_HIGH = 107.9


def is_fm(code: int) -> bool:
    return FM_MIN <= code <= FM_MAX


def is_header(code: int) -> bool:
    return COUNT_MIN <= code <= COUNT_MAX


def header_count(code: int) -> int:
    return code - NO_AF


def legal(code: int) -> bool:
    if not isinstance(code, int) or isinstance(code, bool):
        return False
    if code < 0 or code > 255:
        return False
    if code in (0, FILLER, NO_AF, AM_FOLLOWS):
        return True
    if is_fm(code) or is_header(code):
        return True
    return False


def to_mhz(code: int) -> float | None:
    if not is_fm(code):
        return None
    return round(87.5 + code * 0.1, 1)


def from_mhz(mhz: float) -> int:
    code = int(round((float(mhz) - 87.5) * 10))
    if not is_fm(code):
        raise ValueError(f"{mhz} 不在调频交替频率带内")
    recovered = to_mhz(code)
    if recovered is None or abs(recovered - round(float(mhz), 1)) > 0.05:
        raise ValueError(f"{mhz} 对不齐 0.1 MHz 栅格")
    return code


def in_band(code: int) -> bool:
    mhz = to_mhz(code)
    if mhz is None:
        return False
    return BAND_LOW - 0.001 <= mhz <= BAND_HIGH + 0.001


def describe(code: int) -> dict:
    if not isinstance(code, int) or isinstance(code, bool):
        return {"code": code, "legal": False, "mhz": None, "kind": "bad", "label": "无效码"}
    mhz = to_mhz(code)
    if mhz is not None:
        return {"code": code, "legal": True, "mhz": mhz, "kind": "fm", "label": f"{mhz:.1f} MHz"}
    if code == 0:
        return {"code": code, "legal": True, "mhz": None, "kind": "blank", "label": "空码"}
    if code == FILLER:
        return {"code": code, "legal": True, "mhz": None, "kind": "filler", "label": "填充"}
    if code == NO_AF:
        return {"code": code, "legal": True, "mhz": None, "kind": "none", "label": "无交替频率"}
    if is_header(code):
        count = header_count(code)
        return {
            "code": code,
            "legal": True,
            "mhz": None,
            "kind": "header",
            "label": f"随后{count}条",
            "count": count,
        }
    if code == AM_FOLLOWS:
        return {"code": code, "legal": True, "mhz": None, "kind": "am", "label": "后随中波"}
    return {"code": code, "legal": False, "mhz": None, "kind": "oob", "label": "越界码"}


class AfPlan:
    """把连续若干个 0A 组的交替频率码收成一份频率单。

    见到条数头就重新起单。填充和空码跳过。250 后面的一个码记成中波，
    不折成兆赫，避免把中波码误读成调频点。
    """

    def __init__(self) -> None:
        self.header: int | None = None
        self.fm: list[float] = []
        self.notes: list[str] = []
        self.illegal: list[int] = []
        self._am_next = False

    def push(self, code: int) -> None:
        if self._am_next:
            self._am_next = False
            if isinstance(code, int) and 1 <= code <= 15:
                self.notes.append(f"中波码{code}")
            else:
                self.illegal.append(int(code) if isinstance(code, int) else -1)
            return
        info = describe(code)
        if not info["legal"]:
            self.illegal.append(int(code) if isinstance(code, int) else -1)
            return
        if code == AM_FOLLOWS:
            self._am_next = True
            return
        if is_header(code):
            self.header = header_count(code)
            self.fm = []
            return
        if info["mhz"] is None:
            return
        if self.header is not None and len(self.fm) >= self.header:
            self.notes.append("超出声明条数")
        self.fm.append(float(info["mhz"]))

    def push_codes(self, codes: list[int]) -> None:
        for code in codes:
            self.push(code)

    def mhz(self) -> list[float]:
        return list(self.fm)

    def as_dict(self) -> dict:
        return {
            "header": self.header,
            "mhz": self.mhz(),
            "notes": list(self.notes),
            "illegal": list(self.illegal),
        }
