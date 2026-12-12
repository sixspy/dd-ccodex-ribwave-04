"""江岸发射台路由。

路径固定在 /api/studio 下：登录、当前值机、带轴、推进、解码、在播、废组、功率。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ribwave.api.deps import require_staff
from ribwave.api.schemas import DecodeBody, LoginBody, PushBody
from ribwave.config import Settings, load_settings
from ribwave.repos.base import DeskConnection
from ribwave.usecases.boot_desk import BootDesk
from ribwave.usecases.faults import DeskFault
from ribwave.usecases.login_staff import LoginStaff
from ribwave.usecases.preview_group import PreviewGroup
from ribwave.usecases.studio_boards import StudioBoards
from ribwave.usecases.submit_reel import SubmitReel


def build_router(settings: Settings):
    from fastapi import APIRouter

    router = APIRouter()
    login = LoginStaff(settings)
    preview = PreviewGroup(settings)
    submit = SubmitReel(settings)
    boards = StudioBoards(settings)

    @router.post("/api/studio/login")
    def studio_login(body: LoginBody) -> dict:
        try:
            return login.sign_in(body.badge, body.pin)
        except DeskFault as exc:
            raise HTTPException(exc.status, exc.text) from exc

    @router.get("/api/studio/me")
    def studio_me(staff: dict = Depends(require_staff)) -> dict:
        return staff

    @router.get("/api/studio/reels")
    def studio_reels(staff: dict = Depends(require_staff)) -> list:
        del staff
        return boards.reel_timeline()

    @router.post("/api/studio/push")
    def studio_push(body: PushBody, staff: dict = Depends(require_staff)) -> dict:
        try:
            return submit.push(staff["badge"], body.reel_no, body.hex_body, body.note)
        except DeskFault as exc:
            raise HTTPException(exc.status, exc.text) from exc

    @router.post("/api/studio/decode")
    def studio_decode(body: DecodeBody, staff: dict = Depends(require_staff)) -> dict:
        del staff
        with DeskConnection(settings.db_path) as con:
            return preview.run(con, body.hex_body)

    @router.get("/api/studio/on-air")
    def studio_on_air(staff: dict = Depends(require_staff)) -> list:
        del staff
        return boards.on_air()

    @router.get("/api/studio/scrap")
    def studio_scrap(staff: dict = Depends(require_staff)) -> list:
        del staff
        return boards.scrap_pile()

    @router.get("/api/studio/power")
    def studio_power(staff: dict = Depends(require_staff)) -> list:
        del staff
        return boards.power_needles()

    @router.get("/api/studio/coverage")
    def studio_coverage(staff: dict = Depends(require_staff)) -> list:
        del staff
        return boards.coverage_lamps()

    return router


def create_app() -> FastAPI:
    settings = load_settings()
    BootDesk(settings).ensure()
    app = FastAPI(title="江岸发射台")
    app.state.settings = settings
    app.include_router(build_router(settings))
    _mount_page(app, settings.static_dir)
    return app


def _mount_page(app: FastAPI, static_dir: Path) -> None:
    assets = static_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/")
    def index() -> FileResponse:
        page = static_dir / "index.html"
        if not page.is_file():
            raise HTTPException(404, "页面还没放上来")
        return FileResponse(page)
