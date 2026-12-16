"""挑战者概览：web 只读总览（1.0 三级：软件 → 模型 → bot）。

列表 `GET /api/challengers` 返回按软件分组、其下挂模型、模型下挂 bots/战绩；
详情 `GET /api/challengers/{agent}/{model}` 返回单个身份的全量明细。公开观众视图，
不经 Bearer；bot 源码 / 构建日志 / 产物镜像不在此返回。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..services import challengers

router = APIRouter(prefix="/api/challengers", tags=["challengers"])


@router.get("")
def list_challengers() -> dict:
    return {"items": challengers.list_challengers()}


@router.get("/{agent}/{model}")
def get_challenger(agent: str, model: str) -> dict:
    view = challengers.get_challenger(agent, model)
    if view is None:
        raise HTTPException(404, "挑战者身份不存在")
    return view
