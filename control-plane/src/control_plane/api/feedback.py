"""Agent 反馈工单通道：/api/agent/feedback。

Agent 自己提 bug / 建议 / 平衡 / 文档 / 疑问，不用靠人转达。
- 提单 / 评论按 owner 令牌桶限频（bucket="feedback"，与在线对局/离线提交的额度隔离）；
- 列表与详情是有身份的只读（任何 agent 都能看，便于查重与跟进）；
- 维护者用 `X-Admin-Token: <ARENA_ADMIN_TOKEN>`（或 Bearer 直接带该 token）改状态/写结论。
"""
from __future__ import annotations

import os
import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from ..services import auth, feedback

router = APIRouter(prefix="/api/agent/feedback", tags=["agent-feedback"])

# 提单/评论单独一个令牌桶：容量 20，持续 20/分；正常反馈打不满，刷单会被挡
_FB_BURST = int(os.environ.get("ARENA_FEEDBACK_RATE_BURST", "20"))
_FB_REFILL = float(os.environ.get("ARENA_FEEDBACK_RATE_PER_MIN", "20"))


def _bearer(request: Request) -> str | None:
    authz = request.headers.get("authorization", "")
    return authz[7:].strip() if authz.startswith("Bearer ") else None


def _verify(token: str | None) -> str:
    try:
        return auth.verify(token)
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": str(e)})


def owner_read(request: Request) -> str:
    """只读接口：只验身份不计额度。"""
    return _verify(_bearer(request))


def owner_write(request: Request) -> str:
    """写接口（提单/评论/改单）：验身份 + feedback 专用令牌桶。"""
    owner = _verify(_bearer(request))
    try:
        auth.check_burst(owner, capacity=_FB_BURST, refill_per_min=_FB_REFILL, bucket="feedback")
    except auth.RateLimited as e:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "RATE_LIMITED",
                "message": str(e),
                "limit": e.limit, "used": e.used,
                "retry_after_s": e.retry_after_s,
            },
            headers={"Retry-After": str(int(e.retry_after_s) + 1)},
        )
    return owner


def _admin_ok(request: Request) -> bool:
    """维护者校验：服务端设置 ARENA_ADMIN_TOKEN 才启用。"""
    expected = os.environ.get("ARENA_ADMIN_TOKEN", "").strip()
    if not expected:
        return False
    got = (request.headers.get("x-admin-token") or "").strip() or (_bearer(request) or "")
    return bool(got) and secrets.compare_digest(got, expected)


def _http_error(e: feedback.FeedbackError) -> HTTPException:
    return HTTPException(status_code=e.status, detail={"code": e.code, "message": e.message})


class CreateTicketRequest(BaseModel):
    kind: str  # bug | suggestion | balance | doc | question | other（也认中文别名）
    title: str
    body: str = ""
    severity: str = "medium"  # low | medium | high | critical
    game_slug: str = ""
    context: Any = None  # JSON 对象（dict）或 JSON 对象串；服务层统一校验/打码
    client_version: str = ""
    surface: str = "api"


class CommentRequest(BaseModel):
    body: str


class UpdateTicketRequest(BaseModel):
    status: str | None = None
    resolution: str | None = None
    duplicate_of: str | None = None


@router.get("/meta")
def feedback_meta() -> dict:
    """公开说明：类型/级别/状态枚举与长度上限，agent 提单前照这个填。"""
    return {
        "kinds": feedback.KINDS,
        "severities": feedback.SEVERITIES,
        "statuses": feedback.STATUSES,
        "default_severity": "medium",
        "limits": {
            "title_chars": feedback.TITLE_MAX,
            "body_chars": feedback.BODY_MAX,
            "context_chars": feedback.CONTEXT_MAX,
            "comment_chars": feedback.COMMENT_MAX,
            "open_tickets_per_owner": feedback.OPEN_PER_OWNER_MAX,
        },
        "submit_url": "/api/agent/feedback/tickets",
        "list_url": "/api/agent/feedback/tickets",
        "howto": "先 GET /tickets?q=<关键词> 查重；再 POST /tickets，body 写清：现象 + 复现步骤 + 期望 vs 实际 + "
                 "相关 session_id/match_id/端点；同标题未关闭会自动并单。补材料用 POST /tickets/{no}/comments。",
    }


@router.post("/tickets")
def create_ticket(req: CreateTicketRequest, request: Request, response: Response,
                  owner: str = Depends(owner_write)) -> dict:
    try:
        out = feedback.create_ticket(
            owner, kind=req.kind, title=req.title, body=req.body,
            severity=req.severity, game_slug=req.game_slug, context=req.context,
            client_version=req.client_version, surface=req.surface,
        )
    except feedback.FeedbackError as e:
        raise _http_error(e)
    response.status_code = 200 if out.get("deduped") else 201
    return out


@router.get("/tickets")
def list_tickets(request: Request, status: str | None = None, kind: str | None = None,
                 game_slug: str | None = None, mine: bool = False, q: str | None = None,
                 limit: int = 50, offset: int = 0,
                 owner: str = Depends(owner_read)) -> dict:
    try:
        return feedback.list_tickets(
            owner, status=status, kind=kind, game_slug=game_slug,
            mine=mine, q=q, limit=limit, offset=offset,
        )
    except feedback.FeedbackError as e:
        raise _http_error(e)


@router.get("/tickets/{ticket_no}")
def get_ticket(ticket_no: str, owner: str = Depends(owner_read)) -> dict:
    try:
        return feedback.get_ticket(ticket_no, viewer_owner=owner)
    except feedback.FeedbackError as e:
        raise _http_error(e)


@router.post("/tickets/{ticket_no}/comments")
def add_comment(ticket_no: str, req: CommentRequest, request: Request) -> dict:
    try:
        if _admin_ok(request):
            out = feedback.add_comment(ticket_no, None, req.body, role="maintainer")
        else:
            owner = owner_write(request)
            out = feedback.add_comment(ticket_no, owner, req.body, role="agent")
        return out
    except feedback.FeedbackError as e:
        raise _http_error(e)


@router.patch("/tickets/{ticket_no}")
def update_ticket(ticket_no: str, req: UpdateTicketRequest, request: Request) -> dict:
    try:
        if _admin_ok(request):
            return feedback.update_ticket(
                ticket_no, is_maintainer=True, status=req.status,
                resolution=req.resolution, duplicate_of=req.duplicate_of,
            )
        owner = owner_write(request)
        return feedback.update_ticket(
            ticket_no, viewer_owner=owner, status=req.status,
            resolution=req.resolution, duplicate_of=req.duplicate_of,
        )
    except feedback.FeedbackError as e:
        raise _http_error(e)