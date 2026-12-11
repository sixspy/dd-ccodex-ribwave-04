"""入台带轴。每一条推上来的报文都留在这里，不论最后进槽还是进废组堆。"""

from __future__ import annotations

from ribwave.repos.base import DeskConnection


class ReelRepo:
    def insert(
        self,
        con: DeskConnection,
        reel_no: str,
        hex_body: str,
        note: str,
        badge: str,
        received_at: str,
        verdict: str,
        pi_hex: str,
        group_label: str,
        ps_text: str,
    ) -> dict:
        cur = con.execute(
            """
            INSERT INTO incoming_reels(
                reel_no, hex_body, note, badge, received_at, verdict, pi_hex, group_label, ps_text
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                reel_no,
                hex_body,
                note,
                badge,
                received_at,
                verdict,
                pi_hex,
                group_label,
                ps_text,
            ),
        )
        row = con.one("SELECT * FROM incoming_reels WHERE id = ?", (int(cur.lastrowid),))
        return row or {}

    def list_recent(self, con: DeskConnection, limit: int = 80) -> list[dict]:
        return con.all(
            "SELECT * FROM incoming_reels ORDER BY received_at DESC, id DESC LIMIT ?",
            (int(limit),),
        )

    def count(self, con: DeskConnection) -> int:
        row = con.one("SELECT COUNT(*) AS n FROM incoming_reels")
        return int(row["n"]) if row else 0

    def get(self, con: DeskConnection, reel_id: int) -> dict | None:
        return con.one("SELECT * FROM incoming_reels WHERE id = ?", (int(reel_id),))
