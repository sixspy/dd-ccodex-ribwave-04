"""分组预览。只读目录和功率针，不写带轴。

可播要同时满足：报文能拆成四块、校验和组型对得上、节目识别在目录里、
交替频率没有越界、节目名或文本落在基本集里、针位没有高过执照功率。
"""

from __future__ import annotations

from ribwave.config import Settings
from ribwave.domain.group_codec import CodecError, GroupCodec, normalize_hex
from ribwave.domain.models import Reason
from ribwave.repos.base import DeskConnection
from ribwave.repos.pi_repo import PiRepo
from ribwave.repos.power_repo import PowerRepo

CRC_LABEL = {
    "computed": "作曲台现算",
    "attached": "报文自带",
}


class PreviewGroup:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.codec = GroupCodec()
        self.programs = PiRepo()
        self.power = PowerRepo()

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
        reasons = list(reading["reasons"])
        program = None if group.pi == 0 else self.programs.get(con, group.pi_hex)
        needle_view = None
        if group.pi != 0 and program is None:
            reasons.append(Reason("PI_UNKNOWN", f"节目识别 {group.pi_hex} 还没进目录"))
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
                    reasons.append(
                        Reason(
                            "POWER_OVER",
                            f"{needle.site_name}针位 {needle.needle_w} 瓦，高过执照 {licensed} 瓦",
                        )
                    )
        method = str(program["af_method"]) if program else ""
        af_rows = list(reading["af"])
        if method == "B":
            af_rows = [item for item in af_rows if item.get("kind") != "header"]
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
                "ps_address": reading["ps_address"],
                "ps_pair": reading["ps_pair"],
                "radiotext": reading["radiotext"],
                "clock": reading["clock"],
            }
        )
        payload["power"] = needle_view
        payload["reasons"] = [reason.as_dict() for reason in reasons]
        return payload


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
        "ps_address": None,
        "ps_pair": "",
        "radiotext": None,
        "clock": None,
        "uecp": uecp,
        "power": None,
    }
