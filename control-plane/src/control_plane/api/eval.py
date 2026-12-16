"""公开评测接口：题面、提交、试跑、榜单、提交详情（不含源码）、源码学习视图。"""
import os

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services import eval_service

router = APIRouter(prefix="/api/eval", tags=["eval"])

OWNER = "local"


class EvalSubmitRequest(BaseModel):
    name: str
    source: str


class EvalTrialRequest(BaseModel):
    name: str = "trial"
    source: str


@router.get("/games/{slug}/problem")
def get_problem(slug: str) -> dict:
    try:
        return eval_service.problem(slug)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/games/{slug}/exam/start")
def exam_start(slug: str) -> dict:
    """网页端开卷：owner 固定 local，与 agent 通道同一套计时口径。"""
    try:
        return eval_service.start_exam(slug, OWNER)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/games/{slug}/exam/state")
def exam_state(slug: str) -> dict:
    state = eval_service.exam_state(OWNER, slug)
    if state is None:
        return {"started": False, "game_slug": slug}
    return {"started": True, **state}


@router.post("/games/{slug}/submissions", status_code=201)
def submit(slug: str, req: EvalSubmitRequest) -> dict:
    """Web 端提交：owner 固定 local；Agent 走 /api/agent/... 带 token 的通道。"""
    try:
        return eval_service.submit(slug, OWNER, req.name, req.source)
    except eval_service.ExamNotStarted as e:
        raise HTTPException(status_code=409, detail=str(e))
    except eval_service.ExamExpired as e:
        raise HTTPException(status_code=409, detail=str(e))
    except eval_service.EvalLocked as e:
        raise HTTPException(status_code=429, detail=str(e))
    except eval_service.EvalRateLimited as e:
        raise HTTPException(status_code=429, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/games/{slug}/trials")
def trial(slug: str, req: EvalTrialRequest) -> dict:
    """试跑：跑隐藏用例但不落库、不上榜。调参阶段用这个。"""
    try:
        return eval_service.submit(slug, OWNER, req.name, req.source, dry_run=True)
    except eval_service.EvalLocked as e:
        raise HTTPException(status_code=429, detail=str(e))
    except eval_service.EvalRateLimited as e:
        raise HTTPException(status_code=429, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/games/{slug}/leaderboard")
def leaderboard(slug: str, limit: int = 100) -> dict:
    return {"entries": eval_service.leaderboard(slug, limit=max(1, min(limit, 200)))}


@router.get("/submissions/{submission_id}")
def submission(submission_id: str) -> dict:
    row = eval_service.get_submission(submission_id)
    if row is None:
        raise HTTPException(status_code=404, detail="submission not found")
    return row


@router.get("/submissions/{submission_id}/source")
def submission_source(submission_id: str) -> dict:
    """网页端学习用：读一条提交的源码。`ARENA_EVAL_PUBLIC_SOURCE=0` 可关掉。"""
    if os.environ.get("ARENA_EVAL_PUBLIC_SOURCE", "1") in ("0", "false", "False"):
        raise HTTPException(status_code=404, detail="source hidden")
    row = eval_service.get_source(submission_id)
    if row is None:
        raise HTTPException(status_code=404, detail="submission not found")
    return row
