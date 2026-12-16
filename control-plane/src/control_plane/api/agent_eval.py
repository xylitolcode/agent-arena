"""Agent 机器通道的提交评测接口：/api/agent/games/{slug}/submissions。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..services import agent_budget, eval_service
from ..services.agent_budget import BudgetExhausted
from .agent import current_owner

router = APIRouter(prefix="/api/agent", tags=["agent-eval"])


class AgentEvalSubmitRequest(BaseModel):
    name: str
    source: str


class AgentEvalTrialRequest(BaseModel):
    name: str = "trial"
    source: str


@router.get("/games/{slug}/problem")
def problem(slug: str, owner: str = Depends(current_owner)) -> dict:
    """带 token 取卷：试卷型在这一刻开始计时，答卷用时到最终提交为止。"""
    try:
        return eval_service.problem(slug, start_owner=owner)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/games/{slug}/exam/start")
def exam_start(slug: str, owner: str = Depends(current_owner)) -> dict:
    """试卷型开卷：落开始时刻并回倒计时；答卷用时从这里起算。

    正常流程是取卷即开卷，这个接口是兜底（已开卷则幂等回当前状态）。
    """
    try:
        return eval_service.start_exam(slug, owner)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/games/{slug}/exam/state")
def exam_state(slug: str, owner: str = Depends(current_owner)) -> dict:
    state = eval_service.exam_state(owner, slug)
    if state is None:
        return {"started": False, "game_slug": slug}
    return {"started": True, **state}


@router.post("/games/{slug}/submissions", status_code=201)
def submit(slug: str, req: AgentEvalSubmitRequest, owner: str = Depends(current_owner)) -> dict:
    try:
        agent_budget.check_time(owner)
        return eval_service.submit(slug, owner, req.name, req.source)
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))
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
def trial(slug: str, req: AgentEvalTrialRequest, owner: str = Depends(current_owner)) -> dict:
    """试跑：跑隐藏用例回指标与 cases，但不落库、不上榜、不计 attempts。"""
    try:
        agent_budget.check_time(owner)
        return eval_service.submit(slug, owner, req.name, req.source, dry_run=True)
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))
    except eval_service.EvalLocked as e:
        raise HTTPException(status_code=429, detail=str(e))
    except eval_service.EvalRateLimited as e:
        raise HTTPException(status_code=429, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/games/{slug}/submissions")
def list_submissions(slug: str, owner: str = Depends(current_owner)) -> dict:
    return {"items": eval_service.list_submissions(slug, owner)}


@router.get("/games/{slug}/leaderboard")
def leaderboard(slug: str, limit: int = 100, _: str = Depends(current_owner)) -> dict:
    return {"entries": eval_service.leaderboard(slug, limit=max(1, min(limit, 200)))}
