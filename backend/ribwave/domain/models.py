"""发射台里来回传递的四类单据。

RdsGroup 是空中的一组四块。AirSlot 是已经推进播出槽的一条。
ScrapTicket 是废组堆上的退票。PowerNeedle 是某个台址的功率针读数。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Reason:
    code: str
    text: str

    def as_dict(self) -> dict:
        return {"code": self.code, "text": self.text}


@dataclass
class BlockReport:
    name: str
    info: int
    check: int
    syndrome: int
    expected: int
    ok: bool
    error_bit: int | None
    clash: bool

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "info_hex": f"{self.info:04X}",
            "check_hex": f"{self.check:03X}",
            "syndrome_hex": f"{self.syndrome:03X}",
            "expected_hex": f"{self.expected:03X}",
            "ok": self.ok,
            "error_bit": self.error_bit,
            "clash": self.clash,
        }


@dataclass
class RdsGroup:
    pi: int
    group_type: int
    version: str
    tp: int
    pty: int
    aux: int
    blocks: tuple[int, int, int, int]
    checks: tuple[int, int, int, int]
    crc_mode: str
    reports: tuple[BlockReport, ...]
    uecp: dict | None = None

    @property
    def pi_hex(self) -> str:
        return f"{self.pi & 0xFFFF:04X}"

    @property
    def group_code(self) -> str:
        return f"{self.group_type}{self.version}"

    def as_dict(self) -> dict:
        return {
            "pi": self.pi,
            "pi_hex": self.pi_hex,
            "group_type": self.group_type,
            "version": self.version,
            "group_code": self.group_code,
            "tp": self.tp,
            "pty": self.pty,
            "aux": self.aux,
            "blocks": [f"{word:04X}" for word in self.blocks],
            "checks": [f"{word:03X}" for word in self.checks],
            "crc_mode": self.crc_mode,
            "reports": [item.as_dict() for item in self.reports],
            "uecp": self.uecp,
        }


@dataclass
class AirSlot:
    id: int
    reel_id: int
    pi_hex: str
    group_code: str
    group_type: int
    version: str
    pty: int
    pty_name: str
    tp: int
    ta: int
    music: int
    segment_addr: int
    segment_text: str
    af_codes: str
    af_text: str
    encoder_lane: str
    crc_mode: str
    aired_at: str
    call_name: str = ""
    site_code: str = ""
    ps_assembled: str = ""
    af_plan: list[float] = field(default_factory=list)
    rt_assembled: str = ""
    af_declared: int | None = None
    af_received: int = 0
    af_state: str = ""
    af_lamp: str = "off"
    af_label: str = ""

    @classmethod
    def from_mapping(cls, row: dict) -> AirSlot:
        return cls(
            id=int(row["id"]),
            reel_id=int(row["reel_id"]),
            pi_hex=str(row["pi_hex"]),
            group_code=str(row["group_code"]),
            group_type=int(row["group_type"]),
            version=str(row["version"]),
            pty=int(row["pty"]),
            pty_name=str(row["pty_name"]),
            tp=int(row["tp"]),
            ta=int(row["ta"]),
            music=int(row["music"]),
            segment_addr=int(row["segment_addr"]),
            segment_text=str(row["segment_text"]),
            af_codes=str(row["af_codes"]),
            af_text=str(row["af_text"]),
            encoder_lane=str(row["encoder_lane"]),
            crc_mode=str(row["crc_mode"]),
            aired_at=str(row["aired_at"]),
            call_name=str(row.get("call_name", "")),
            site_code=str(row.get("site_code", "")),
            ps_assembled=str(row.get("ps_assembled", "")),
            af_plan=list(row.get("af_plan") or []),
            rt_assembled=str(row.get("rt_assembled", "")),
            af_declared=None if row.get("af_declared") is None else int(row["af_declared"]),
            af_received=int(row.get("af_received") or 0),
            af_state=str(row.get("af_state") or ""),
            af_lamp=str(row.get("af_lamp") or "off"),
            af_label=str(row.get("af_label") or ""),
        )

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "reel_id": self.reel_id,
            "pi_hex": self.pi_hex,
            "group_code": self.group_code,
            "group_type": self.group_type,
            "version": self.version,
            "pty": self.pty,
            "pty_name": self.pty_name,
            "tp": self.tp,
            "ta": self.ta,
            "music": self.music,
            "segment_addr": self.segment_addr,
            "segment_text": self.segment_text,
            "af_codes": self.af_codes,
            "af_text": self.af_text,
            "encoder_lane": self.encoder_lane,
            "crc_mode": self.crc_mode,
            "aired_at": self.aired_at,
            "call_name": self.call_name,
            "site_code": self.site_code,
            "ps_assembled": self.ps_assembled,
            "af_plan": list(self.af_plan),
            "rt_assembled": self.rt_assembled,
            "af_declared": self.af_declared,
            "af_received": self.af_received,
            "af_state": self.af_state,
            "af_lamp": self.af_lamp,
            "af_label": self.af_label,
        }


@dataclass
class ScrapTicket:
    id: int
    reel_id: int
    reason_code: str
    reason_text: str
    pi_hex: str
    hex_body: str
    piled_at: str
    reel_no: str = ""

    @classmethod
    def from_mapping(cls, row: dict) -> ScrapTicket:
        return cls(
            id=int(row["id"]),
            reel_id=int(row["reel_id"]),
            reason_code=str(row["reason_code"]),
            reason_text=str(row["reason_text"]),
            pi_hex=str(row["pi_hex"]),
            hex_body=str(row["hex_body"]),
            piled_at=str(row["piled_at"]),
            reel_no=str(row.get("reel_no", "")),
        )

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "reel_id": self.reel_id,
            "reason_code": self.reason_code,
            "reason_text": self.reason_text,
            "pi_hex": self.pi_hex,
            "hex_body": self.hex_body,
            "piled_at": self.piled_at,
            "reel_no": self.reel_no,
        }


@dataclass
class PowerNeedle:
    id: int
    site_code: str
    site_name: str
    needle_w: int
    licensed_w: int
    reflected_w: int
    vswr_x100: int
    alarm: str
    sampled_at: str

    @classmethod
    def from_mapping(cls, row: dict) -> PowerNeedle:
        return cls(
            id=int(row["id"]),
            site_code=str(row["site_code"]),
            site_name=str(row["site_name"]),
            needle_w=int(row["needle_w"]),
            licensed_w=int(row["licensed_w"]),
            reflected_w=int(row["reflected_w"]),
            vswr_x100=int(row["vswr_x100"]),
            alarm=str(row["alarm"]),
            sampled_at=str(row["sampled_at"]),
        )

    @property
    def ratio(self) -> float:
        if self.licensed_w <= 0:
            return 0.0
        return round(self.needle_w / self.licensed_w, 3)

    @property
    def vswr(self) -> float:
        return round(self.vswr_x100 / 100.0, 2)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "site_code": self.site_code,
            "site_name": self.site_name,
            "needle_w": self.needle_w,
            "licensed_w": self.licensed_w,
            "reflected_w": self.reflected_w,
            "vswr_x100": self.vswr_x100,
            "vswr": self.vswr,
            "alarm": self.alarm,
            "sampled_at": self.sampled_at,
            "ratio": self.ratio,
            "over": self.needle_w > self.licensed_w,
        }
