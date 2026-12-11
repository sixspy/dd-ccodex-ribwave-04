"""发射功率针。每个台址取采样时间最新的一根。"""

from __future__ import annotations

from ribwave.domain.models import PowerNeedle
from ribwave.repos.base import DeskConnection


class PowerRepo:
    def count(self, con: DeskConnection) -> int:
        row = con.one("SELECT COUNT(*) AS n FROM tx_power")
        return int(row["n"]) if row else 0

    def insert_sample(
        self,
        con: DeskConnection,
        site_code: str,
        site_name: str,
        needle_w: int,
        licensed_w: int,
        reflected_w: int,
        vswr_x100: int,
        alarm: str,
        sampled_at: str,
    ) -> PowerNeedle:
        cur = con.execute(
            """
            INSERT INTO tx_power(
                site_code, site_name, needle_w, licensed_w, reflected_w, vswr_x100, alarm, sampled_at
            ) VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                site_code,
                site_name,
                int(needle_w),
                int(licensed_w),
                int(reflected_w),
                int(vswr_x100),
                alarm,
                sampled_at,
            ),
        )
        row = con.one("SELECT * FROM tx_power WHERE id = ?", (int(cur.lastrowid),))
        return PowerNeedle.from_mapping(row or {})

    def latest_for_site(self, con: DeskConnection, site_code: str) -> PowerNeedle | None:
        row = con.one(
            """
            SELECT * FROM tx_power
            WHERE site_code = ?
            ORDER BY sampled_at DESC, id DESC
            LIMIT 1
            """,
            (site_code,),
        )
        if row is None:
            return None
        return PowerNeedle.from_mapping(row)

    def list_latest(self, con: DeskConnection) -> list[PowerNeedle]:
        rows = con.all("SELECT * FROM tx_power ORDER BY sampled_at DESC, id DESC")
        seen: set[str] = set()
        picked: list[PowerNeedle] = []
        for row in rows:
            if row["site_code"] in seen:
                continue
            seen.add(row["site_code"])
            picked.append(PowerNeedle.from_mapping(row))
        picked.sort(key=lambda item: item.site_code)
        return picked
