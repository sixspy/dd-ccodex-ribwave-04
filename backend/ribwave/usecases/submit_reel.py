"""推进一条带轴。预览可播就写播出槽，否则写废组堆。两条路用同一笔连接提交。

口径定在乙路径：残缺交替频率表的分组单独抽离进废组匣留证，完整覆盖灯
对它维持熄灭；同批其余频表完备的合规分组照常入正式播出册，各自计账。
一次推送就是一批，互不连坐；并发推送靠库级写锁串行化，不靠进程内锁。
"""

from __future__ import annotations

from ribwave.config import Settings, isoformat, utc_now
from ribwave.domain.af_codes import AfTracker
from ribwave.repos.af_repo import AfRepo
from ribwave.repos.air_repo import AirRepo
from ribwave.repos.base import DeskConnection
from ribwave.repos.reel_repo import ReelRepo
from ribwave.repos.scrap_repo import ScrapRepo
from ribwave.repos.staff_repo import StaffRepo
from ribwave.usecases.faults import DeskFault
from ribwave.usecases.preview_group import PreviewGroup

LANES = {
    "主值": "主编码",
    "备值": "备编码",
    "夜班": "监听编码",
}


class SubmitReel:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.preview = PreviewGroup(settings)
        self.reels = ReelRepo()
        self.air = AirRepo()
        self.scrap = ScrapRepo()
        self.staff = StaffRepo()
        self.af = AfRepo()

    def push(self, badge: str, reel_no: str, hex_body: str, note: str = "", when: str | None = None) -> dict:
        cleaned_no = (reel_no or "").strip()
        if not cleaned_no:
            raise DeskFault(400, "带号是空的")
        if len(cleaned_no) > 40:
            raise DeskFault(400, "带号太长")
        moment = when or isoformat(utc_now())
        remark = (note or "").strip()[:200]
        with DeskConnection(self.settings.db_path) as con:
            # 先拿库级写锁再读交替频率历史：两路残缺频率表并发推送时，
            # 后到的一方必须看到先到者刚写下的表，按「新报头压掉未收满
            # 的旧表」退组，不能各自读同一份旧状态后双双落成正式行。
            con.begin_write()
            view = self.preview.run(con, hex_body)
            person = self.staff.get_by_badge(con, badge)
            lane = LANES.get(str(person["desk"]), "未排班") if person else "未排班"
            segment_addr, segment_text = _segment(view)
            verdict = "aired" if view["airable"] else "scrapped"
            reel = self.reels.insert(
                con,
                reel_no=cleaned_no,
                hex_body=str(view.get("normalized") or ""),
                note=remark,
                badge=badge,
                received_at=moment,
                verdict=verdict,
                pi_hex=str(view.get("pi_hex") or ""),
                group_label=str(view.get("group_code") or ""),
                ps_text=segment_text,
            )
            af_state = view.get("af_state") or {}
            aired = None
            piled = None
            if view["airable"]:
                slot = self.air.place(
                    con,
                    {
                        "reel_id": reel["id"],
                        "pi_hex": view["pi_hex"],
                        "group_code": view["group_code"],
                        "group_type": int(view["group_type"]),
                        "version": view["version"],
                        "pty": int(view["pty"]),
                        "pty_name": view["pty_name"],
                        "tp": int(view["tp"] or 0),
                        "ta": -1 if view["ta"] is None else int(view["ta"]),
                        "music": -1 if view["music"] is None else int(view["music"]),
                        "segment_addr": segment_addr,
                        "segment_text": segment_text,
                        "af_codes": ",".join(str(item["code"]) for item in view["af"]),
                        "af_text": " / ".join(str(item["label"]) for item in view["af"]),
                        "encoder_lane": lane,
                        "crc_mode": view["crc_mode"],
                        "aired_at": moment,
                        "af_declared": af_state.get("declared"),
                        "af_received": af_state.get("received") or 0,
                        "af_state": af_state.get("state") or "",
                        "af_lamp": af_state.get("lamp") or "off",
                        "af_label": af_state.get("label") or "",
                    },
                )
                aired = slot.as_dict()
            else:
                reasons = view["reasons"] or [{"code": "REJECT", "text": "不能进槽"}]
                ticket = self.scrap.pile(
                    con,
                    reel_id=int(reel["id"]),
                    reason_code=str(reasons[0]["code"]),
                    reason_text="；".join(str(item["text"]) for item in reasons),
                    pi_hex=str(view.get("pi_hex") or ""),
                    hex_body=str(view.get("normalized") or ""),
                    piled_at=moment,
                )
                piled = ticket.as_dict()
                piled["reel_no"] = cleaned_no
            lamp = None
            if view.get("af_carries") and view.get("pi_hex"):
                tracker = AfTracker(
                    declared=af_state.get("declared"),
                    received=af_state.get("received") or 0,
                    open=af_state.get("open") or False,
                    truncated=af_state.get("truncated") or False,
                    overflow=af_state.get("overflow") or False,
                )
                # 这组自己因为交替频率表残缺点名退组，才把节目级覆盖灯压红。
                bad_af = any(str(item.get("code")) == "AF_TRUNC" for item in view["reasons"])
                lamp = self.af.save(
                    con,
                    pi_hex=str(view.get("pi_hex")),
                    tracker=tracker,
                    bad=bool(bad_af and not view["airable"]),
                    moment=moment,
                )
        return {
            "reel": reel,
            "on_air": aired,
            "scrap": piled,
            "preview": view,
            "coverage_lamp": lamp,
        }


def _segment(view: dict) -> tuple[int, str]:
    if view.get("ps_address") is not None and view.get("ps_pair"):
        return int(view["ps_address"]), str(view["ps_pair"])
    radio = view.get("radiotext") or None
    if radio and radio.get("clean") and radio.get("text"):
        return int(radio["address"]), str(radio["text"])
    clock = view.get("clock") or None
    if clock and clock.get("ok") and clock.get("iso"):
        return 0, str(clock["iso"])
    if view.get("ps_pair"):
        return int(view.get("ps_address") or 0), str(view["ps_pair"])
    return 0, ""
