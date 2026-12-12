"""分组预览。只读目录和功率针，不写带轴。

可播要同时满足：报文能拆成四块、校验和组型对得上、节目识别在目录里、
交替频率没有越界、节目名或文本落在基本集里、针位没有高过执照功率。

交替频率表横跨若干个 0A 组，所以判断要接在库里已存的收口状态后面：
报头声明条数收满才点亮完整覆盖；收短的组判截断，不能点亮覆盖灯，
也不能进正式播出册。结构上就不对的组（校验、组型、空节目识别）
不喂交替频率状态，免得拿坏数据压坏别组的灯。
"""

from __future__ import annotations

from ribwave.config import Settings
from ribwave.domain.group_codec import CodecError, GroupCodec, normalize_hex
from ribwave.domain.models import Reason
from ribwave.repos.af_repo import AfRepo
from ribwave.repos.base import DeskConnection
from ribwave.repos.pi_repo import PiRepo
from ribwave.repos.power_repo import PowerRepo

CRC_LABEL = {
    "computed": "作曲台现算",
    "attached": "报文自带",
}

STRUCTURAL = {"CRC_FAIL", "AB_CLASH", "PI_BLANK"}


class PreviewGroup:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.codec = GroupCodec()
        self.programs = PiRepo()
        self.power = PowerRepo()
        self.af = AfRepo()

    def run(self, con: DeskConnection, hex_body: str) -> dict:
        normalized = normalize_hex(hex_body)
        try:
            group = self.codec.parse(hex_body)
        except CodecError as exc:
            extra = exc.extra or {}
            return _blank(
                [Reason(exc.code, exc.text)],
                normalized=str(extra.get("normalized") or normalized),
                uecp=extra.get("uecp"),
            )
        reading = self.codec.interpret(group)
        raw_reasons = list(reading["reasons"])
        program = None if group.pi == 0 else self.programs.get(con, group.pi_hex)
        needle_view = None
        if group.pi != 0 and program is None:
            raw_reasons.append(Reason("PI_UNKNOWN", f"节目识别 {group.pi_hex} 还没进目录"))
        if program is not None:
            needle = self.power.latest_for_site(con, str(program["site_code"]))
            licensed = int(program["licensed_erp_w"])
            if needle is not None:
                needle_view = {
                    "site_code": needle.site_code,
                    "site_name": needle.site_name,
                    "needle_w": needle.needle_w,
                    "licensed_w": licensed,
                    "alarm": needle.alarm,
                    "ratio": round(needle.needle_w / licensed, 3) if licensed else 0,
                }
                if needle.needle_w > licensed:
                    raw_reasons.append(
                        Reason(
                            "POWER_OVER",
                            f"{needle.site_name}针位 {needle.needle_w} 瓦，高过执照 {licensed} 瓦",
                        )
                    )
        method = str(program["af_method"]) if program else ""
        af_rows = list(reading["af"])
        if method == "B":
            af_rows = [item for item in af_rows if item.get("kind") != "header"]
        structural_ok = not any(reason.code in STRUCTURAL for reason in raw_reasons)
        af_state, af_reasons = self._af_verdict(con, group, method, program is not None, structural_ok)
        # 交替频率的判语由跨组追踪器统一给出，避免单帧和跨组两套口径打架。
        reasons = [item for item in raw_reasons if item.code not in ("AF_TRUNC", "AF_RANGE")]
        reasons.extend(af_reasons)
        payload = _blank(reasons, normalized=normalized, uecp=group.uecp, parsed=True)
        payload.update(
            {
                "airable": not reasons,
                "crc_mode": group.crc_mode,
                "crc_label": CRC_LABEL.get(group.crc_mode, group.crc_mode),
                "pi_hex": group.pi_hex,
                "pi": group.pi,
                "call_name": "" if program is None else str(program["call_name"]),
                "coverage": "" if program is None else str(program["coverage"]),
                "site_code": "" if program is None else str(program["site_code"]),
                "af_method": method,
                "group_code": group.group_code,
                "group_type": group.group_type,
                "version": group.version,
                "pty": group.pty,
                "pty_name": reading["pty_name"],
                "tp": group.tp,
                "ta": reading["ta"],
                "music": reading["music"],
                "di": reading["di"],
                "blocks": [item.as_dict() for item in group.reports],
                "af": af_rows,
                "af_state": af_state,
                "af_lamp": af_state.get("lamp", "off"),
                "af_carries": bool(af_state.get("carries")),
                "ps_address": reading["ps_address"],
                "ps_pair": reading["ps_pair"],
                "radiotext": reading["radiotext"],
                "clock": reading["clock"],
            }
        )
        payload["power"] = needle_view
        payload["reasons"] = [reason.as_dict() for reason in reasons]
        return payload

    def _af_verdict(
        self,
        con: DeskConnection,
        group,
        method: str,
        program_known: bool,
        structural_ok: bool,
    ) -> tuple[dict, list[Reason]]:
        """把本组两个交替频率码接在已存表的收口状态后面再判一次。

        单看一帧会把跨组续传误判成截断，单看整批又分不清是哪一组收短了，
        所以先从库里的追踪器状态回放，再只取本组喂进去时产生的事件。
        预览是只读的：判出来的新状态只回给调用方，不落库。
        """
        carries = group.group_type == 0 and group.version == "A" and method != "B"
        if not carries:
            state = _no_af_state()
            if method == "B":
                state.update(
                    {
                        "state": "unknown",
                        "complete": False,
                        "label": "方法 B 不在此帧解析交替频率",
                    }
                )
            return state, []
        tracker = self.af.load_tracker(con, group.pi_hex)
        state = tracker.as_dict()
        state["carries"] = bool(program_known)
        state["skipped"] = True
        state["events"] = []
        if not program_known:
            # 目录里没有的节目识别不落覆灯，也不推进任何节目的表。
            state["carries"] = False
            return state, []
        if not structural_ok:
            # 坏报文不推进交替频率状态，只把当前灯的判断原样回给预览。
            return state, []
        left = (group.blocks[2] >> 8) & 0xFF
        right = group.blocks[2] & 0xFF
        events = tracker.feed([left, right], ref=group.pi_hex)
        reasons: list[Reason] = []
        for event in events:
            kind = event.get("kind")
            cause = event.get("cause")
            if kind == "illegal":
                reasons.append(Reason("AF_RANGE", str(event["label"])))
                continue
            if kind not in ("truncated", "overflow"):
                continue
            if cause == "new_header":
                # 新报头压掉了还没收满的旧表：两路残表在同一节目上叠车。
                # 后到的一组按争用缺项退组，避免双双落成正式行。
                reasons.append(
                    Reason(
                        "AF_TRUNC",
                        "新报头压掉未收满的交替频率表，本组按争用缺项退组",
                    )
                )
            else:
                reasons.append(Reason("AF_TRUNC", str(event["label"])))
        state = tracker.as_dict()
        state["carries"] = True
        state["tracker"] = tracker.as_mapping()
        state["path"] = "B"
        state["events"] = events
        state["lamp_text"] = state.get("label") or ""
        if any(reason.code == "AF_TRUNC" for reason in reasons):
            # 本组已经因残表退组：覆盖灯对它维持熄灭，不显示续传待定。
            state["lamp"] = "red"
            state["lamp_text"] = "完整覆盖灯熄灭：本组交替频率表残缺"
        elif state.get("state") == "incomplete" and state.get("declared") is not None:
            # 续传中不算齐全，但也不把本组按截断作废：下一组还可能接上。
            state["lamp"] = "amber"
            state["lamp_text"] = "完整覆盖灯待定：交替频率表续传中"
        return state, reasons


def _no_af_state() -> dict:
    return {
        "declared": None,
        "received": 0,
        "open": False,
        "state": "none",
        "truncated": False,
        "overflow": False,
        "complete": False,
        "label": "本组不带交替频率表",
        "mhz": [],
        "lamp": "off",
        "lamp_text": "完整覆盖灯无表",
        "carries": False,
    }


def _blank(reasons: list[Reason], normalized: str = "", uecp: dict | None = None, parsed: bool = False) -> dict:
    return {
        "parsed": parsed,
        "airable": False,
        "reasons": [reason.as_dict() for reason in reasons],
        "normalized": normalized,
        "crc_mode": "",
        "crc_label": "",
        "pi_hex": "",
        "pi": None,
        "call_name": "",
        "coverage": "",
        "site_code": "",
        "af_method": "",
        "group_code": "",
        "group_type": None,
        "version": "",
        "pty": None,
        "pty_name": "",
        "tp": None,
        "ta": None,
        "music": None,
        "di": None,
        "blocks": [],
        "af": [],
        "af_state": _no_af_state(),
        "af_lamp": "off",
        "af_carries": False,
        "ps_address": None,
        "ps_pair": "",
        "radiotext": None,
        "clock": None,
        "uecp": uecp,
        "power": None,
    }
