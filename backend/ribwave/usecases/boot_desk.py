"""冷启动。值机、目录和功率先落库，带轴再走推进用例，避免种子绕开校验。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from ribwave.config import Settings, isoformat
from ribwave.domain.clock_group import date_to_mjd
from ribwave.domain.group_codec import GroupCodec
from ribwave.repos.base import DeskConnection
from ribwave.repos.pi_repo import PiRepo
from ribwave.repos.power_repo import PowerRepo
from ribwave.repos.staff_repo import StaffRepo
from ribwave.security.passwords import hash_pin
from ribwave.usecases.submit_reel import SubmitReel


class BootDesk:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.staff = StaffRepo()
        self.programs = PiRepo()
        self.power = PowerRepo()
        self.submit = SubmitReel(settings)
        self.codec = GroupCodec()

    def ensure(self) -> None:
        with DeskConnection(self.settings.db_path) as con:
            if self.staff.count(con) > 0:
                return
            payload = self._read_fixture()
            for person in payload["staff"]:
                self.staff.insert(
                    con,
                    badge=person["badge"],
                    display_name=person["display_name"],
                    pin_hash=hash_pin(person["pin"], self.settings.pbkdf2_rounds),
                    desk=person["desk"],
                )
            for program in payload["programs"]:
                self.programs.upsert(
                    con,
                    pi_hex=program["pi_hex"],
                    call_name=program["call_name"],
                    country_ecc=program["country_ecc"],
                    coverage=program["coverage"],
                    site_code=program["site_code"],
                    licensed_erp_w=int(program["licensed_erp_w"]),
                    af_method=program["af_method"],
                )
            for sample in payload["power"]:
                needle = int(sample["needle_w"])
                licensed = int(sample["licensed_w"])
                vswr = int(sample["vswr_x100"])
                if needle > licensed:
                    alarm = "超执照"
                elif vswr >= 200:
                    alarm = "驻波偏高"
                else:
                    alarm = "平稳"
                self.power.insert_sample(
                    con,
                    site_code=sample["site_code"],
                    site_name=sample["site_name"],
                    needle_w=needle,
                    licensed_w=licensed,
                    reflected_w=int(sample["reflected_w"]),
                    vswr_x100=vswr,
                    alarm=alarm,
                    sampled_at=sample["sampled_at"],
                )
        self._push_reels(payload["reels"])

    def _read_fixture(self) -> dict:
        raw = self.settings.fixture_path.read_text(encoding="utf-8")
        return json.loads(raw)

    def _push_reels(self, reels: list[dict]) -> None:
        base = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)
        for spec in reels:
            group = self._build_group(spec)
            rendered = self.codec.render(group)
            if spec.get("corrupt"):
                rendered = self.codec.corrupt_check(rendered, index=int(spec.get("corrupt_index", 3)))
            moment = isoformat(base + timedelta(minutes=int(spec.get("minute", 0))))
            self.submit.push(
                badge=str(spec.get("badge") or "rib01"),
                reel_no=str(spec["reel_no"]),
                hex_body=rendered,
                note=str(spec.get("note") or ""),
                when=moment,
            )

    def _build_group(self, spec: dict):
        pi = int(str(spec["pi_hex"]), 16)
        kind = str(spec.get("kind") or "type0")
        if kind == "text":
            return self.codec.build_text(
                pi=pi,
                version=str(spec.get("version") or "A"),
                tp=int(spec.get("tp") or 0),
                pty=int(spec.get("pty") or 0),
                ab_flag=int(spec.get("ab") or 0),
                address=int(spec.get("address") or 0),
                chars=str(spec["chars"]),
            )
        if kind == "clock":
            if "mjd" in spec:
                mjd = int(spec["mjd"])
            else:
                mjd = date_to_mjd(int(spec["year"]), int(spec["month"]), int(spec["day"]))
            return self.codec.build_clock(
                pi=pi,
                tp=int(spec.get("tp") or 0),
                pty=int(spec.get("pty") or 0),
                mjd=mjd,
                hour=int(spec.get("hour") or 0),
                minute=int(spec.get("minute_of_clock") or 0),
                offset_sign=int(spec.get("offset_sign") or 1),
                half_hours=int(spec.get("half_hours") or 0),
            )
        af = spec.get("af")
        pair = None if not af else (int(af[0]), int(af[1]))
        return self.codec.build_type0(
            pi=pi,
            version=str(spec.get("version") or "A"),
            tp=int(spec.get("tp") or 0),
            pty=int(spec.get("pty") or 0),
            ta=int(spec.get("ta") or 0),
            music=int(spec.get("ms") if spec.get("ms") is not None else 1),
            di=int(spec.get("di") or 0),
            address=int(spec.get("address") or 0),
            af_pair=pair,
            chars=str(spec.get("chars") or "  "),
        )
