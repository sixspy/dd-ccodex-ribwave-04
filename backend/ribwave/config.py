"""运行参数。库路径、口令迭代和静态页都从这里读，不在模块导入时绑死。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    root: Path
    db_path: Path
    static_dir: Path
    fixture_path: Path
    session_hours: int
    pbkdf2_rounds: int


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def isoformat(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def load_settings() -> Settings:
    raw_db = os.environ.get("RIBWAVE_DB", "").strip()
    if raw_db:
        db_path = Path(raw_db)
    else:
        db_path = ROOT / "data" / "ribwave.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    rounds = int(os.environ.get("RIBWAVE_PBKDF2_ROUNDS", "12000"))
    if rounds < 200:
        rounds = 200
    hours = int(os.environ.get("RIBWAVE_SESSION_HOURS", "12"))
    if hours < 1:
        hours = 1
    return Settings(
        root=ROOT,
        db_path=db_path,
        static_dir=ROOT / "static",
        fixture_path=ROOT / "fixtures" / "desk_seed.json",
        session_hours=hours,
        pbkdf2_rounds=rounds,
    )


def expires_at(hours: int, start: datetime | None = None) -> str:
    base = start or utc_now()
    return isoformat(base + timedelta(hours=hours))
