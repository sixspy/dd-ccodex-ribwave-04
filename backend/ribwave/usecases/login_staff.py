"""工号口令登录。会话写进 session_tokens，不留在进程字典里。"""

from __future__ import annotations

from ribwave.config import Settings
from ribwave.repos.base import DeskConnection
from ribwave.repos.staff_repo import StaffRepo
from ribwave.security.passwords import verify_pin
from ribwave.security.session_store import SessionStore
from ribwave.usecases.faults import DeskFault


class LoginStaff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.staff = StaffRepo()
        self.sessions = SessionStore()

    def sign_in(self, badge: str, pin: str) -> dict:
        with DeskConnection(self.settings.db_path) as con:
            row = self.staff.get_by_badge(con, badge or "")
            if row is None or not verify_pin(pin or "", str(row["pin_hash"])):
                raise DeskFault(401, "工号或口令不对")
            token = self.sessions.issue(con, int(row["id"]), str(row["badge"]), self.settings.session_hours)
        return {
            "token": token,
            "badge": row["badge"],
            "display_name": row["display_name"],
            "desk": row["desk"],
        }

    def current(self, token: str) -> dict:
        row = self.sessions.resolve(self.settings.db_path, token)
        if row is None:
            raise DeskFault(401, "会话不在或已过期")
        return {
            "badge": row["badge"],
            "display_name": row["display_name"],
            "desk": row["desk"],
        }
