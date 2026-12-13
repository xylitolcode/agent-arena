"""健康与就绪探针。

GET /health  —— 进程存活，不连外部依赖。
GET /ready   —— 自检 PG / Redis 连通性，全部 ok 才 200。
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..clients import check_pg, check_redis

router = APIRouter(tags=["probe"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/ready")
def ready() -> JSONResponse:
    pg_ok = check_pg()
    redis_ok = check_redis()
    body = {
        "status": "ok" if pg_ok and redis_ok else "degraded",
        "checks": {"postgres": "ok" if pg_ok else "fail", "redis": "ok" if redis_ok else "fail"},
    }
    return JSONResponse(body, status_code=200 if pg_ok and redis_ok else 503)
