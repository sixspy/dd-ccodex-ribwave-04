"""播出槽。只有预览判可播的组才会写到这里。"""

from __future__ import annotations

from ribwave.domain.models import AirSlot
from ribwave.repos.base import DeskConnection


class AirRepo:
    def place(self, con: DeskConnection, fields: dict) -> AirSlot:
        cur = con.execute(
            """
            INSERT INTO on_air_slots(
                reel_id, pi_hex, group_code, group_type, version, pty, pty_name, tp, ta, music,
                segment_addr, segment_text, af_codes, af_text, encoder_lane, crc_mode, aired_at,
                af_declared, af_received, af_state, af_lamp, af_label
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                int(fields["reel_id"]),
                fields["pi_hex"],
                fields["group_code"],
                int(fields["group_type"]),
                fields["version"],
                int(fields["pty"]),
                fields["pty_name"],
                int(fields["tp"]),
                int(fields["ta"]),
                int(fields["music"]),
                int(fields["segment_addr"]),
                fields["segment_text"],
                fields["af_codes"],
                fields["af_text"],
                fields["encoder_lane"],
                fields["crc_mode"],
                fields["aired_at"],
                fields.get("af_declared"),
                int(fields.get("af_received") or 0),
                str(fields.get("af_state") or ""),
                str(fields.get("af_lamp") or "off"),
                str(fields.get("af_label") or ""),
            ),
        )
        row = con.one("SELECT * FROM on_air_slots WHERE id = ?", (int(cur.lastrowid),))
        return AirSlot.from_mapping(row or {})

    def list_recent(self, con: DeskConnection, limit: int = 120) -> list[AirSlot]:
        rows = con.all(
            "SELECT * FROM on_air_slots ORDER BY aired_at DESC, id DESC LIMIT ?",
            (int(limit),),
        )
        return [AirSlot.from_mapping(row) for row in rows]

