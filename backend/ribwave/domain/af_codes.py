"""交替频率码。

调频码 1 到 204 对应 87.6 MHz 到 107.9 MHz，步进 0.1。
205 是填充，224 表示没有交替频率，225 到 249 声明后面有几条，
250 表示下一条改用中波码。206 到 223 以及 251 以上不能上播出槽。

交替频率表横跨若干个 0A 组：报头先声明条数，后面的组接着报频点。
一个组只有两个字节，声明超过两条时天然要跨组续传，不能只看单帧就
判死。只有遇到填充、空码、无交替频率、新的报头或整批收口时，收不
满声明条数才算截断。截断的表不许点亮完整覆盖，也不许把残表混进
正式播出册。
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

TERMINATORS = (0, FILLER, NO_AF)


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


def lamp_for(view: dict | None) -> dict:
    """把一张交替频率表的收口状态翻成覆盖灯。

    只有声明条数收满且没有截断/溢出时才点亮。续传中、无表、残缺
    一律不亮，避免拿残表冒充完整覆盖。
    """
    if not view:
        return {"lamp": "off", "complete": False, "text": "完整覆盖灯无表：本节目未报交替频率", "lamp_text": "完整覆盖灯无表：本节目未报交替频率"}
    state = str(view.get("state") or "none")
    if view.get("truncated") or state in ("truncated", "illegal"):
        text = "完整覆盖灯熄灭：交替频率表残缺"
        return {"lamp": "red", "complete": False, "text": text, "lamp_text": text}
    if state == "overflow":
        text = "完整覆盖灯熄灭：交替频率条数越界"
        return {"lamp": "red", "complete": False, "text": text, "lamp_text": text}
    if state == "complete" and bool(view.get("complete", True)):
        text = "完整覆盖灯点亮：交替频率表齐全"
        return {"lamp": "green", "complete": True, "text": text, "lamp_text": text}
    if state == "incomplete":
        text = "完整覆盖灯待定：交替频率表续传中"
        return {"lamp": "amber", "complete": False, "text": text, "lamp_text": text}
    text = "完整覆盖灯无表：本节目未报交替频率"
    return {"lamp": "off", "complete": False, "text": text, "lamp_text": text}


class AfTracker:
    """跨组、跨带轴累计一张交替频率表的收口状态。

    每喂一个组，就把状态推进一格。收口发生在填充、空码、无交替频率、
    新报头，或调用方显式 seal 整批时。截断只在收口时判定：报头声明
    N 条，收口时只收到 k 条且 k<N。`cause` 记下是谁收的口，调用方据此
    分辨「本帧自己截断」还是「上一张表被新报头顶掉」。
    """

    def __init__(
        self,
        declared: int | None = None,
        received: int = 0,
        open: bool = False,
        truncated: bool = False,
        overflow: bool = False,
    ) -> None:
        self.declared = declared
        self.received = int(received)
        self.open = bool(open)
        self.truncated = bool(truncated)
        self.overflow = bool(overflow)
        self.mhz: list[float] = []

    @classmethod
    def from_mapping(cls, row: dict | None) -> "AfTracker":
        if not row:
            return cls()
        declared = row.get("declared")
        return cls(
            declared=None if declared is None else int(declared),
            received=int(row.get("received") or 0),
            open=bool(row.get("open")),
            truncated=bool(row.get("truncated")),
            overflow=bool(row.get("overflow")),
        )

    def as_mapping(self) -> dict:
        return {
            "declared": self.declared,
            "received": self.received,
            "open": int(self.open),
            "truncated": int(self.truncated),
            "overflow": int(self.overflow),
        }

    def _count(self, ref: str | None) -> list[dict]:
        self.received += 1
        if self.declared is not None and self.received > self.declared:
            self.overflow = True
            return [
                {
                    "kind": "overflow",
                    "cause": "count",
                    "declared": self.declared,
                    "received": self.received,
                    "ref": ref,
                    "label": f"交替频率超出报头声明条数（{self.received}>{self.declared}）",
                }
            ]
        return []

    def _seal(self, ref: str | None, cause: str) -> list[dict]:
        """收口当前这张表。cause: terminator / new_header / seal。"""
        if not self.open:
            return []
        self.open = False
        if self.declared is not None and self.received < self.declared:
            self.truncated = True
            return [
                {
                    "kind": "truncated",
                    "cause": cause,
                    "declared": self.declared,
                    "received": self.received,
                    "ref": ref,
                    "label": (
                        f"交替频率表截断：报头声明 {self.declared} 条，"
                        f"收口只接到 {self.received} 条"
                    ),
                }
            ]
        if self.declared is not None and self.received > self.declared:
            self.overflow = True
            return [
                {
                    "kind": "overflow",
                    "cause": cause,
                    "declared": self.declared,
                    "received": self.received,
                    "ref": ref,
                    "label": f"交替频率超出报头声明条数（{self.received}>{self.declared}）",
                }
            ]
        # 收满且收口：这张表齐全。先前的跳过装饰到此为止。
        self.truncated = False
        self.overflow = False
        return []


    def feed(self, codes: list[int], ref: str | None = None) -> list[dict]:
        events: list[dict] = []
        index = 0
        total = len(codes)
        while index < total:
            code = codes[index]
            info = describe(code)
            if not info["legal"]:
                events.append(
                    {
                        "kind": "illegal",
                        "cause": "code",
                        "code": code if isinstance(code, int) else -1,
                        "ref": ref,
                        "label": f"交替频率码 {code} 不在调频带规则内",
                    }
                )
                index += 1
                continue
            if is_header(code):
                events.extend(self._seal(ref, "new_header"))
                self.declared = header_count(code)
                self.received = 0
                self.open = True
                # 新报头另起一张表，上一张的截断记在事件里，不拖累新表判定。
                self.truncated = False
                self.overflow = False
                index += 1
                continue
            if code == AM_FOLLOWS:
                if index + 1 < total:
                    following = codes[index + 1]
                    if isinstance(following, int) and 1 <= following <= 15:
                        if self.open:
                            events.extend(self._count(ref))
                    else:
                        events.append(
                            {
                                "kind": "illegal",
                                "cause": "am",
                                "code": following if isinstance(following, int) else -1,
                                "ref": ref,
                                "label": f"中波码 {following} 不在 1 到 15",
                            }
                        )
                    index += 2
                    continue
                index += 1
                continue
            if code in TERMINATORS:
                events.extend(self._seal(ref, "terminator"))
                index += 1
                continue
            if self.open:
                events.extend(self._count(ref))
                if info["mhz"] is not None:
                    self.mhz.append(float(info["mhz"]))
            index += 1
        return events

    def seal(self, ref: str | None = None) -> list[dict]:
        return self._seal(ref, "seal")

    def complete(self) -> bool:
        return (
            self.declared is not None
            and self.received >= self.declared
            and not self.truncated
            and not self.overflow
        )

    def state(self) -> str:
        if self.truncated:
            return "truncated"
        if self.overflow:
            return "overflow"
        if self.declared is None:
            return "none"
        if self.received >= self.declared:
            return "complete"
        return "incomplete"

    def label(self) -> str:
        state = self.state()
        if state == "truncated":
            return f"交替频率表截断：报头声明 {self.declared} 条，只接到 {self.received} 条"
        if state == "overflow":
            return f"交替频率超出报头声明条数（{self.received}>{self.declared}）"
        if state == "complete":
            return f"交替频率齐全 {self.received}/{self.declared}"
        if state == "incomplete":
            return f"交替频率续传中：报头声明 {self.declared} 条，已接到 {self.received} 条"
        return "本批没有交替频率报头"

    def as_dict(self) -> dict:
        view = {
            "declared": self.declared,
            "received": self.received,
            "open": self.open,
            "state": self.state(),
            "truncated": self.truncated,
            "overflow": self.overflow,
            "complete": self.complete(),
            "label": self.label(),
            "mhz": list(self.mhz),
        }
        view.update(lamp_for(view))
        return view


def frame_af(codes: list[int], ref: str | None = None) -> dict:
    """只看单帧的交替频率收口结果，供分组预览和编解码使用。

    单帧没有跨组上下文：报头声明超过两条时属于正常续传，不判截断；
    帧内出现填充、空码、无交替频率或第二个报头才算收口。
    """
    tracker = AfTracker()
    events = tracker.feed(codes, ref)
    return {"events": events, "state": tracker.as_dict()}


def rejects(events: list[dict]) -> list[dict]:
    """本组自己把表收短了才拒绝；被新报头顶掉的旧表只记灯，不连坐新组。"""
    bad: list[dict] = []
    for event in events:
        kind = event.get("kind")
        cause = event.get("cause")
        if kind == "overflow":
            bad.append(event)
        elif kind == "truncated" and cause in ("terminator", "seal"):
            bad.append(event)
    return bad


class AfPlan:
    """把连续若干个 0A 组的交替频率码收成一份频率单。

    见到条数头就重新起单。填充和空码跳过。250 后面的一个码记成中波，
    不折成兆赫，避免把中波码误读成调频点。报头声明了几条、实际收到
    几条要分开记：收不满就是截断，不能拿一张残缺表冒充完整覆盖。
    """

    def __init__(self) -> None:
        self.header: int | None = None
        self.fm: list[float] = []
        self.notes: list[str] = []
        self.illegal: list[int] = []
        self.truncated_flag = False
        self.overflow_flag = False
        self._am_next = False

    @property
    def declared(self) -> int | None:
        return self.header

    @property
    def received(self) -> int:
        return len(self.fm)

    def truncated(self) -> bool:
        return self.truncated_flag

    def complete(self) -> bool:
        return (
            self.header is not None
            and len(self.fm) >= self.header
            and not self.truncated_flag
            and not self.overflow_flag
            and not self.illegal
        )

    def state(self) -> str:
        if self.truncated_flag:
            return "truncated"
        if self.overflow_flag:
            return "overflow"
        if self.illegal:
            return "illegal"
        if self.header is None:
            return "none"
        if len(self.fm) < self.header:
            return "incomplete"
        if len(self.fm) == self.header:
            return "complete"
        return "overflow"

    def label(self) -> str:
        state = self.state()
        if state == "truncated":
            return f"交替频率表截断：报头声明 {self.header} 条，在播册只收到 {len(self.fm)} 条"
        if state == "complete":
            return f"交替频率齐全 {len(self.fm)}/{self.header}"
        if state == "overflow":
            return f"超出报头声明条数（{len(self.fm)}>{self.header}）"
        if state == "illegal":
            return "在播册里有不在调频带规则内的交替频率码"
        if state == "incomplete":
            return f"交替频率续传中 {len(self.fm)}/{self.header}"
        return "在播册还没有交替频率报头"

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
            self.truncated_flag = False
            self.overflow_flag = False
            return
        if info["mhz"] is None:
            if self.header is not None and len(self.fm) < self.header:
                self.truncated_flag = True
            return
        if self.header is not None:
            if len(self.fm) >= self.header:
                self.overflow_flag = True
                self.notes.append("超出声明条数")
        self.fm.append(float(info["mhz"]))

    def push_codes(self, codes: list[int]) -> None:
        for code in codes:
            self.push(code)

    def mhz(self) -> list[float]:
        return list(self.fm)

    def as_dict(self) -> dict:
        view = {
            "header": self.header,
            "declared": self.declared,
            "received": self.received,
            "state": self.state(),
            "complete": self.complete(),
            "truncated": self.truncated(),
            "overflow": self.overflow_flag,
            "label": self.label(),
            "mhz": self.mhz(),
            "notes": list(self.notes),
            "illegal": list(self.illegal),
        }
        view.update(lamp_for(view))
        return view
