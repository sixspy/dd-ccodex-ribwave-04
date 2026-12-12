"""发射台库连接。

每次进入 with 都保证表存在。提交或回滚由退出时决定，
调用方不要在外面再关一次。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS staff (
    id INTEGER PRIMARY KEY,
    badge TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    pin_hash TEXT NOT NULL,
    desk TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS session_tokens (
    token TEXT PRIMARY KEY,
    staff_id INTEGER NOT NULL,
    badge TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY (staff_id) REFERENCES staff(id)
);

CREATE TABLE IF NOT EXISTS pi_catalog (
    pi_hex TEXT PRIMARY KEY,
    call_name TEXT NOT NULL,
    country_ecc TEXT NOT NULL,
    coverage TEXT NOT NULL,
    site_code TEXT NOT NULL,
    licensed_erp_w INTEGER NOT NULL,
    af_method TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incoming_reels (
    id INTEGER PRIMARY KEY,
    reel_no TEXT NOT NULL,
    hex_body TEXT NOT NULL,
    note TEXT NOT NULL,
    badge TEXT NOT NULL,
    received_at TEXT NOT NULL,
    verdict TEXT NOT NULL,
    pi_hex TEXT NOT NULL,
    group_label TEXT NOT NULL,
    ps_text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS on_air_slots (
    id INTEGER PRIMARY KEY,
    reel_id INTEGER NOT NULL,
    pi_hex TEXT NOT NULL,
    group_code TEXT NOT NULL,
    group_type INTEGER NOT NULL,
    version TEXT NOT NULL,
    pty INTEGER NOT NULL,
    pty_name TEXT NOT NULL,
    tp INTEGER NOT NULL,
    ta INTEGER NOT NULL,
    music INTEGER NOT NULL,
    segment_addr INTEGER NOT NULL,
    segment_text TEXT NOT NULL,
    af_codes TEXT NOT NULL,
    af_text TEXT NOT NULL,
    encoder_lane TEXT NOT NULL,
    crc_mode TEXT NOT NULL,
    aired_at TEXT NOT NULL,
    FOREIGN KEY (reel_id) REFERENCES incoming_reels(id)
);

CREATE TABLE IF NOT EXISTS reject_pile (
    id INTEGER PRIMARY KEY,
    reel_id INTEGER NOT NULL,
    reason_code TEXT NOT NULL,
    reason_text TEXT NOT NULL,
    pi_hex TEXT NOT NULL,
    hex_body TEXT NOT NULL,
    piled_at TEXT NOT NULL,
    FOREIGN KEY (reel_id) REFERENCES incoming_reels(id)
);

CREATE TABLE IF NOT EXISTS tx_power (
    id INTEGER PRIMARY KEY,
    site_code TEXT NOT NULL,
    site_name TEXT NOT NULL,
    needle_w INTEGER NOT NULL,
    licensed_w INTEGER NOT NULL,
    reflected_w INTEGER NOT NULL,
    vswr_x100 INTEGER NOT NULL,
    alarm TEXT NOT NULL,
    sampled_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS af_coverage (
    pi_hex TEXT PRIMARY KEY,
    declared INTEGER,
    received INTEGER NOT NULL,
    open INTEGER NOT NULL,
    truncated INTEGER NOT NULL,
    overflow INTEGER NOT NULL,
    state TEXT NOT NULL,
    lamp TEXT NOT NULL,
    label TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_reels_time ON incoming_reels(received_at);
CREATE INDEX IF NOT EXISTS ix_air_pi ON on_air_slots(pi_hex, aired_at);
CREATE INDEX IF NOT EXISTS ix_session_exp ON session_tokens(expires_at);
CREATE INDEX IF NOT EXISTS ix_power_site ON tx_power(site_code, sampled_at);
"""

# 老库补列：播出槽里记下本组交替频率表的快照，看板不必回放重算。
SLOT_COLUMNS = (
    ("af_declared", "INTEGER"),
    ("af_received", "INTEGER NOT NULL DEFAULT 0"),
    ("af_state", "TEXT NOT NULL DEFAULT ''"),
    ("af_lamp", "TEXT NOT NULL DEFAULT 'off'"),
    ("af_label", "TEXT NOT NULL DEFAULT ''"),
)


def row_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


class DeskConnection:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._con: sqlite3.Connection | None = None

    def __enter__(self) -> DeskConnection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(self.path, timeout=30.0)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA foreign_keys = ON")
        self._con.execute("PRAGMA busy_timeout = 30000")
        self._con.executescript(SCHEMA)
        self._con.execute("PRAGMA journal_mode = WAL")
        self._con.execute("PRAGMA synchronous = NORMAL")
        self._migrate()
        return self

    def _migrate(self) -> None:
        existing = {
            str(row["name"])
            for row in self._con.execute("PRAGMA table_info(on_air_slots)").fetchall()  # type: ignore[union-attr]
        }
        for name, decl in SLOT_COLUMNS:
            if name in existing:
                continue
            self._con.execute(f"ALTER TABLE on_air_slots ADD COLUMN {name} {decl}")  # type: ignore[union-attr]

    def __exit__(self, exc_type, exc, tb) -> bool:
        if self._con is None:
            return False
        try:
            if exc_type is None:
                self._con.commit()
            else:
                self._con.rollback()
        finally:
            self._con.close()
            self._con = None
        return False

    @property
    def raw(self) -> sqlite3.Connection:
        if self._con is None:
            raise RuntimeError("连接还没打开")
        return self._con

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        return self.raw.execute(sql, params)

    def begin_write(self) -> None:
        """显式拿库级写锁（BEGIN IMMEDIATE）。

        并发推送两路残缺频率表时，先到的先读历史、后到的必须等它提交，
        避免两边都按同一份旧表判「续传中」而双双落成正式行。
        """
        if self._con is None:
            raise RuntimeError("连接还没打开")
        if not self._con.in_transaction:
            self._con.execute("BEGIN IMMEDIATE")

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        return row_dict(self.execute(sql, params).fetchone())

    def all(self, sql: str, params: tuple = ()) -> list[dict]:
        return [row_dict(row) or {} for row in self.execute(sql, params).fetchall()]
