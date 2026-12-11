"""从 Authorization 取出令牌，再向会话表核对值机员。"""

from __future__ import annotations

from fastapi import Header, HTTPException, Request

from ribwave.usecases.faults import DeskFault
from ribwave.usecases.login_staff import LoginStaff


def bearer_token(authorization: str | None = Header(default=None)) -> str:
    if not authorization:
        raise HTTPException(401, "会话不在或已过期")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(401, "会话不在或已过期")
    return token.strip()


def require_staff(request: Request, authorization: str | None = Header(default=None)) -> dict:
    token = bearer_token(authorization)
    try:
        return LoginStaff(request.app.state.settings).current(token)
    except DeskFault as exc:
        raise HTTPException(exc.status, exc.text) from exc
