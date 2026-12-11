"""uvicorn 入口。业务路由在 api.app_routes，这里只把应用交出去。"""

from __future__ import annotations

from ribwave.api.app_routes import create_app

app = create_app()
