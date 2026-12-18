"""FastAPI 应用工厂与生命周期。M1：仅挂探针路由，启动时连本机 PG / Redis。"""
import asyncio
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import clients
from .api.anticheat import router as anticheat_router
from .api.analytics import router as analytics_router
from .api.agent import router as agent_router
from .api.agent_eval import router as agent_eval_router
from .api.catalog import router as catalog_router
from .api.challengers import router as challengers_router
from .api.challenge import router as challenge_router
from .api.eval import router as eval_router
from .api.health import router as health_router
from .api.ladder import router as ladder_router
from .api.live import router as live_router
from .api.replay import router as replay_router
from .api.ws_live import router as ws_live_router
from .api.live_agent import router as live_agent_router
from .api.live_arena import router as live_arena_router
from .api.feedback import router as feedback_router
from .config import settings
from .models.db import init_db
from .services import live_gc, live_session


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    clients.init_clients()
    try:
        # 上次进程留下的 pending/running 房没人接，起服务时先收尸，免得大厅全是脏房
        killed = live_session.sweep_stale()
        if any(killed.values()):
            print(f"[live] swept stale rooms: {killed}")
    except Exception:  # noqa: BLE001 - 起服务不能因为清理失败起不来
        traceback.print_exc()
    gc_task = asyncio.create_task(live_gc.gc_loop())
    try:
        yield
    finally:
        gc_task.cancel()
        clients.close_clients()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.include_router(health_router)
    app.include_router(catalog_router)
    app.include_router(challengers_router)
    app.include_router(analytics_router)
    app.include_router(anticheat_router)
    app.include_router(agent_router)
    app.include_router(challenge_router)
    app.include_router(eval_router)
    app.include_router(agent_eval_router)
    app.include_router(ladder_router)
    app.include_router(live_router)
    app.include_router(replay_router)
    app.include_router(ws_live_router)
    app.include_router(live_agent_router)
    app.include_router(live_arena_router)
    app.include_router(feedback_router)
    return app


app = create_app()
