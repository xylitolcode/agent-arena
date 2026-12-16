"""能力分析（公开只读）：同模型比 agent 底座、同底座比模型、按单题拆解。

- `GET /api/analytics/overview`：全部 principal 的评测/对战聚合（矩阵与对比视图）
- `GET /api/analytics/games/{slug}`：单个评测题/对战题的选手明细与尝试时间线
- `GET /api/analytics/owners/{owner_id}`：单个 agent×模型 的完整档案
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..services import analytics

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
def overview() -> dict:
    return analytics.overview()


@router.get("/games/{slug}")
def game_detail(slug: str) -> dict:
    data = analytics.game_detail(slug)
    if data is None:
        raise HTTPException(404, "题目不存在")
    return data


@router.get("/owners/{owner_id}")
def owner_detail(owner_id: str) -> dict:
    data = analytics.owner_detail(owner_id)
    if data is None:
        raise HTTPException(404, "选手不存在")
    return data