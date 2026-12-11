"""节目识别目录。未进这张表的 PI，分组只能进废组堆。"""

from __future__ import annotations

from ribwave.repos.base import DeskConnection


class PiRepo:
    def count(self, con: DeskConnection) -> int:
        row = con.one("SELECT COUNT(*) AS n FROM pi_catalog")
        return int(row["n"]) if row else 0

    def upsert(
        self,
        con: DeskConnection,
        pi_hex: str,
        call_name: str,
        country_ecc: str,
        coverage: str,
        site_code: str,
        licensed_erp_w: int,
        af_method: str,
    ) -> None:
        con.execute(
            """
            INSERT INTO pi_catalog(pi_hex, call_name, country_ecc, coverage, site_code, licensed_erp_w, af_method)
            VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(pi_hex) DO UPDATE SET
                call_name = excluded.call_name,
                country_ecc = excluded.country_ecc,
                coverage = excluded.coverage,
                site_code = excluded.site_code,
                licensed_erp_w = excluded.licensed_erp_w,
                af_method = excluded.af_method
            """,
            (
                pi_hex.upper(),
                call_name,
                country_ecc,
                coverage,
                site_code,
                int(licensed_erp_w),
                af_method,
            ),
        )

    def get(self, con: DeskConnection, pi_hex: str) -> dict | None:
        return con.one("SELECT * FROM pi_catalog WHERE pi_hex = ?", (pi_hex.upper(),))

    def list_all(self, con: DeskConnection) -> list[dict]:
        return con.all("SELECT * FROM pi_catalog ORDER BY pi_hex")
