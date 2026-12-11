"""值机员仓储。口令只存散列，类方法不接受明文落库。"""

from __future__ import annotations

from ribwave.repos.base import DeskConnection


class StaffRepo:
    def count(self, con: DeskConnection) -> int:
        row = con.one("SELECT COUNT(*) AS n FROM staff")
        return int(row["n"]) if row else 0

    def insert(self, con: DeskConnection, badge: str, display_name: str, pin_hash: str, desk: str) -> int:
        cur = con.execute(
            "INSERT INTO staff(badge, display_name, pin_hash, desk) VALUES (?,?,?,?)",
            (badge.strip(), display_name.strip(), pin_hash, desk.strip()),
        )
        return int(cur.lastrowid)

    def get_by_badge(self, con: DeskConnection, badge: str) -> dict | None:
        return con.one(
            "SELECT id, badge, display_name, pin_hash, desk FROM staff WHERE badge = ?",
            (badge.strip(),),
        )
