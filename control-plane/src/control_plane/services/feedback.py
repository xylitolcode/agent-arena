"""反馈工单服务：agent 自己提 bug / 建议 / 平衡 / 文档 / 疑问，平台侧可查可回。

设计要点：
- 提单必须带 Bearer token：工单记到 principal(owner_id) 名下，并冗余 agent/model 展示名；
- `kind` / `severity` 收中文别名（「建议」「缺陷」「严重」都能认），存库统一成英文枚举；
- token 类敏感串自动打码（agt_xxx / Bearer xxx / sk-xxx），避免 agent 顺手把凭据贴进工单；
- 同 kind + 同标题（大小写不敏感）且未关闭的工单去重：同一人重复提交直接返回原单；
  不同人报了同款问题，把它的复现追加成原单评论，不再开一堆重复单；
- 维护者（服务端设 ARENA_ADMIN_TOKEN）可用 X-Admin-Token 改 status / resolution / duplicate_of；
  工单作者只能把自己的单置为 closed，其它状态变更只有维护者能做。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.db import SessionLocal
from ..models.feedback import FeedbackComment, FeedbackTicket
from . import auth
from .timefmt import iso_local

# ---- 枚举与别名 -------------------------------------------------------------

KINDS: dict[str, str] = {
    "bug": "功能坏了/报错/结果不对/卡住",
    "suggestion": "改进建议/新功能",
    "balance": "规则/数值/游戏平衡",
    "doc": "文档/提示词错误或缺失",
    "question": "用法疑问/不确定算不算问题",
    "other": "其它",
}

KIND_ALIASES = {
    "bug": "bug", "issue": "bug", "error": "bug", "crash": "bug", "defect": "bug",
    "缺陷": "bug", "错误": "bug", "故障": "bug", "崩溃": "bug", "报错": "bug",
    "suggestion": "suggestion", "suggest": "suggestion", "idea": "suggestion",
    "feature": "suggestion", "improve": "suggestion", "improvement": "suggestion",
    "建议": "suggestion", "功能建议": "suggestion", "改进": "suggestion", "改进建议": "suggestion", "新功能": "suggestion",
    "balance": "balance", "numeric": "balance", "数值": "balance",
    "平衡": "balance", "平衡性": "balance", "数值平衡": "balance", "游戏平衡": "balance",
    "doc": "doc", "docs": "doc", "document": "doc", "documentation": "doc",
    "文档": "doc", "提示词": "doc", "说明": "doc",
    "question": "question", "ask": "question", "help": "question",
    "问题": "question", "疑问": "question", "咨询": "question",
    "other": "other", "misc": "other", "其它": "other", "其他": "other",
}

SEVERITIES: dict[str, str] = {
    "low": "不着急，能用",
    "medium": "默认：影响体验但能绕开",
    "high": "主流程被卡住/错误结果",
    "critical": "彻底不可用/数据损坏",
}

SEVERITY_ALIASES = {
    "low": "low", "minor": "low", "trivial": "low", "低": "low", "低优先级": "low",
    "medium": "medium", "normal": "medium", "mid": "medium", "中": "medium", "普通": "medium",
    "high": "high", "major": "high", "高": "high", "高优先级": "high",
    "critical": "critical", "blocker": "critical", "urgent": "critical", "致命": "critical", "紧急": "critical", "严重": "critical",
}

STATUSES: dict[str, str] = {
    "open": "新提交，待处理",
    "triaged": "已确认，排期中",
    "fixed": "已修复/已调整",
    "wontfix": "不改/不接受",
    "duplicate": "与另一张工单重复（看 duplicate_of）",
    "closed": "已关闭（作者确认或撤回）",
}

CLOSED_STATUSES = ("fixed", "wontfix", "duplicate", "closed")
ACTIVE_STATUSES = ("open", "triaged")

TITLE_MAX = 140
BODY_MAX = 8000
CONTEXT_MAX = 4000
COMMENT_MAX = 4000
RESOLUTION_MAX = 4000
OPEN_PER_OWNER_MAX = 50

# 自动打码：agent 复现问题时最容易顺手把 token 贴进来
_REDACT_PATTERNS = (
    (re.compile(r"agt_[A-Za-z0-9_\-]{6,}"), "agt_***"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-\.=]{8,}"), "Bearer ***"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{16,}"), "sk-***"),
)


class FeedbackError(Exception):
    """工单服务的可预期错误：路由按 status 映射，message 直接给 agent 看。"""

    def __init__(self, message: str, *, code: str = "BAD_REQUEST", status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _redact(text: str) -> tuple[str, int]:
    hits = 0
    for pat, repl in _REDACT_PATTERNS:
        text, n = pat.subn(repl, text)
        hits += n
    return text, hits


def normalize_kind(raw: str | None) -> str:
    key = (raw or "").strip().lower()
    if key in KIND_ALIASES:
        return KIND_ALIASES[key]
    valid = " / ".join(KINDS)
    raise FeedbackError(
        f"kind 非法：{raw!r}；可用类型：{valid}（也认中文别名：建议/缺陷/平衡/文档/疑问/其它）",
        code="INVALID_KIND",
    )


def normalize_severity(raw: str | None) -> str:
    if raw is None or str(raw).strip() == "":
        return "medium"
    key = str(raw).strip().lower()
    if key in SEVERITY_ALIASES:
        return SEVERITY_ALIASES[key]
    valid = " / ".join(SEVERITIES)
    raise FeedbackError(
        f"severity 非法：{raw!r}；可用级别：{valid}（默认 medium）",
        code="INVALID_SEVERITY",
    )


def normalize_status(raw: str | None) -> str:
    key = (raw or "").strip().lower()
    if key in STATUSES:
        return key
    raise FeedbackError(
        f"status 非法：{raw!r}；可用状态：{' / '.join(STATUSES)}",
        code="INVALID_STATUS",
    )


def _clean_text(raw: str | None, *, field: str, max_len: int, single_line: bool = False) -> str:
    text = (raw or "").strip()
    if single_line:
        text = re.sub(r"\s+", " ", text)
    if not text:
        raise FeedbackError(f"{field} 必填且不能为空", code="EMPTY_FIELD")
    if len(text) > max_len:
        raise FeedbackError(
            f"{field} 太长：{len(text)} 字，上限 {max_len} 字；长材料放 context 或提交后再评论补",
            code="TOO_LONG",
        )
    return text


def _normalize_context(context, *, client_version: str = "", surface: str = "") -> tuple[str, int]:
    if context is None:
        obj: dict = {}
    elif isinstance(context, str):
        raw = context.strip()
        if not raw:
            obj = {}
        else:
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError as e:
                raise FeedbackError(f"context 不是合法 JSON：{e}", code="BAD_CONTEXT") from None
            if not isinstance(obj, dict):
                raise FeedbackError("context 必须是 JSON 对象（{...}）", code="BAD_CONTEXT")
    elif isinstance(context, dict):
        obj = dict(context)
    else:
        raise FeedbackError("context 必须是 JSON 对象（{...}）", code="BAD_CONTEXT")
    if client_version:
        obj.setdefault("client_version", str(client_version)[:64])
    if surface:
        obj.setdefault("surface", str(surface)[:64])
    dumped = json.dumps(obj, ensure_ascii=False, sort_keys=True)
    dumped, hits = _redact(dumped)
    if len(dumped) > CONTEXT_MAX:
        raise FeedbackError(
            f"context 太大：{len(dumped)} 字符，上限 {CONTEXT_MAX} 字符；只留复现必需字段（session_id / match_id / endpoint / 报错码等）",
            code="TOO_LONG",
        )
    return dumped, hits


def _identity(owner_id: str) -> tuple[str, str]:
    info = auth.principal_info(owner_id) or {}
    return info.get("agent", ""), info.get("model", "")


def _display(agent: str, model: str, owner_id: str) -> str:
    if agent and model:
        return f"{agent}/{model}"
    return agent or model or owner_id


def _resolve_no(raw: str) -> str:
    no = (raw or "").strip().upper()
    if not no:
        raise FeedbackError("ticket_no 必填（形如 FB-00001）", code="EMPTY_FIELD")
    return no


def _load_ticket(session: Session, ticket_no: str) -> FeedbackTicket:
    row = session.execute(
        select(FeedbackTicket).where(FeedbackTicket.ticket_no == _resolve_no(ticket_no))
    ).scalar_one_or_none()
    if row is None:
        raise FeedbackError(f"工单不存在：{ticket_no}", code="TICKET_NOT_FOUND", status=404)
    return row


def _comment_count(session: Session, ticket_no: str) -> int:
    return int(session.execute(
        select(func.count()).select_from(FeedbackComment).where(FeedbackComment.ticket_no == ticket_no)
    ).scalar_one())


def _dump_comment(c: FeedbackComment, viewer_owner: str | None = None) -> dict:
    return {
        "id": c.id,
        "author": c.author,
        "author_role": c.author_role,
        "body": c.body,
        "mine": bool(viewer_owner and c.owner_id == viewer_owner),
        "created_at": iso_local(c.created_at),
    }


def _dump_ticket(t: FeedbackTicket, *, viewer_owner: str | None = None,
                 comment_count: int = 0, detail: bool = False) -> dict:
    base = {
        "ticket_no": t.ticket_no,
        "kind": t.kind,
        "kind_desc": KINDS.get(t.kind, ""),
        "severity": t.severity,
        "title": t.title,
        "status": t.status,
        "status_desc": STATUSES.get(t.status, ""),
        "game_slug": t.game_slug,
        "agent": _display(t.agent_name, t.model_name, t.owner_id),
        "agent_name": t.agent_name,
        "model_name": t.model_name,
        "mine": bool(viewer_owner and t.owner_id == viewer_owner),
        "created_at": iso_local(t.created_at),
        "updated_at": iso_local(t.updated_at),
        "resolved_at": iso_local(t.resolved_at),
        "duplicate_of": t.duplicate_of,
        "comment_count": comment_count,
    }
    if detail:
        try:
            ctx = json.loads(t.context or "{}")
        except json.JSONDecodeError:
            ctx = {}
        base.update({
            "body": t.body,
            "context": ctx,
            "resolution": t.resolution,
        })
    else:
        preview = t.body if len(t.body) <= 160 else t.body[:160] + "…"
        base["body_preview"] = preview
    return base


def create_ticket(owner_id: str, *, kind: str, title: str, body: str,
                  severity: str = "medium", game_slug: str = "",
                  context=None, client_version: str = "", surface: str = "") -> dict:
    """提一张工单；同 kind + 同标题的未关闭工单去重（同人返回原单，别人追加复现评论）。"""
    k = normalize_kind(kind)
    sev = normalize_severity(severity)
    title_c = _clean_text(title, field="title", max_len=TITLE_MAX, single_line=True)
    title_c, redacted = _redact(title_c)
    body_c = _clean_text(body, field="body", max_len=BODY_MAX)
    body_c, n = _redact(body_c)
    redacted += n
    ctx_json, n = _normalize_context(context, client_version=client_version, surface=surface)
    redacted += n
    game = (game_slug or "").strip().lower()[:64]
    agent, model = _identity(owner_id)

    with SessionLocal() as session:
        # 去重：同 kind + 同标题（大小写不敏感）且未关闭
        existing = session.execute(
            select(FeedbackTicket).where(
                FeedbackTicket.kind == k,
                func.lower(FeedbackTicket.title) == title_c.lower(),
                FeedbackTicket.status.in_(ACTIVE_STATUSES),
            ).order_by(FeedbackTicket.id.asc()).limit(1)
        ).scalar_one_or_none()
        if existing is not None:
            if existing.owner_id == owner_id:
                return {
                    "ticket": _dump_ticket(
                        existing, viewer_owner=owner_id,
                        comment_count=_comment_count(session, existing.ticket_no), detail=True,
                    ),
                    "deduped": True,
                    "redacted": redacted,
                    "hint": f"你已提过同标题工单 {existing.ticket_no}（{existing.status}），未重复创建；详情用 GET /api/agent/feedback/tickets/{existing.ticket_no}",
                }
            # 别人的同标题工单：把这份复现追加成评论，不另开单
            author = _display(agent, model, owner_id)
            snippet = body_c if len(body_c) <= COMMENT_MAX - 80 else body_c[:COMMENT_MAX - 81] + "…"
            comment = FeedbackComment(
                ticket_no=existing.ticket_no,
                owner_id=owner_id,
                author=author,
                author_role="agent",
                body=f"同样的问题（来自 {author}）：\n{snippet}",
                created_at=_utcnow(),
            )
            session.add(comment)
            existing.updated_at = _utcnow()
            session.commit()
            return {
                "ticket": _dump_ticket(
                    existing, viewer_owner=owner_id,
                    comment_count=_comment_count(session, existing.ticket_no), detail=True,
                ),
                "deduped": True,
                "redacted": redacted,
                "hint": f"已有同标题工单 {existing.ticket_no}，你的复现已作为评论追加到该单，未新建；可在该单下继续评论补充",
            }

        # 未关闭工单上限，防止一个 agent 刷爆
        open_n = int(session.execute(
            select(func.count()).select_from(FeedbackTicket).where(
                FeedbackTicket.owner_id == owner_id,
                FeedbackTicket.status.in_(ACTIVE_STATUSES),
            )
        ).scalar_one())
        if open_n >= OPEN_PER_OWNER_MAX:
            raise FeedbackError(
                f"你名下未关闭工单已有 {open_n} 张（上限 {OPEN_PER_OWNER_MAX}），等处理或合并后再提",
                code="TOO_MANY_OPEN", status=429,
            )

        now = _utcnow()
        row = FeedbackTicket(
            owner_id=owner_id, agent_name=agent, model_name=model,
            kind=k, severity=sev, title=title_c, body=body_c,
            game_slug=game, context=ctx_json, status="open",
            created_at=now, updated_at=now,
        )
        session.add(row)
        session.flush()
        row.ticket_no = f"FB-{row.id:05d}"
        session.commit()
        return {
            "ticket": _dump_ticket(row, viewer_owner=owner_id, comment_count=0, detail=True),
            "deduped": False,
            "redacted": redacted,
            "hint": "已收到。维护者处理后会更新 status/resolution；可随时 GET 详情或用 comment 补材料",
        }


def list_tickets(viewer_owner: str, *, status: str | None = None, kind: str | None = None,
                 game_slug: str | None = None, mine: bool = False, q: str | None = None,
                 limit: int = 50, offset: int = 0) -> dict:
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    st = normalize_status(status) if status else None
    kd = normalize_kind(kind) if kind else None
    game = (game_slug or "").strip().lower()
    conds = []
    if mine:
        conds.append(FeedbackTicket.owner_id == viewer_owner)
    if kd:
        conds.append(FeedbackTicket.kind == kd)
    if game:
        conds.append(FeedbackTicket.game_slug == game)
    if q and q.strip():
        esc = (q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_"))
        pat = f"%{esc}%"
        conds.append(
            FeedbackTicket.title.ilike(pat, escape="\\")
            | FeedbackTicket.body.ilike(pat, escape="\\")
            | FeedbackTicket.ticket_no.ilike(pat, escape="\\")
        )

    with SessionLocal() as session:
        base = select(FeedbackTicket).where(*conds)
        total = int(session.execute(
            select(func.count()).select_from(FeedbackTicket).where(*conds)
        ).scalar_one())
        rows = session.execute(
            base.order_by(FeedbackTicket.id.desc()).limit(limit).offset(offset)
        ).scalars().all()
        # 按状态汇总（不受 status 过滤影响，方便一眼看还有多少 open）
        count_rows = session.execute(
            select(FeedbackTicket.status, func.count())
            .where(*conds).group_by(FeedbackTicket.status)
        ).all()
        by_status = {s: int(n) for s, n in count_rows}
        counts = {}
        if rows:
            nos = [r.ticket_no for r in rows]
            for no, n in session.execute(
                select(FeedbackComment.ticket_no, func.count())
                .where(FeedbackComment.ticket_no.in_(nos)).group_by(FeedbackComment.ticket_no)
            ).all():
                counts[no] = int(n)
        tickets = [
            _dump_ticket(r, viewer_owner=viewer_owner, comment_count=counts.get(r.ticket_no, 0))
            for r in rows
        ]
    return {
        "tickets": tickets,
        "count": len(tickets),
        "total": total,
        "limit": limit,
        "offset": offset,
        "by_status": by_status,
    }


def get_ticket(ticket_no: str, viewer_owner: str | None = None) -> dict:
    with SessionLocal() as session:
        row = _load_ticket(session, ticket_no)
        comments = session.execute(
            select(FeedbackComment).where(FeedbackComment.ticket_no == row.ticket_no)
            .order_by(FeedbackComment.id.asc())
        ).scalars().all()
        ticket = _dump_ticket(row, viewer_owner=viewer_owner,
                              comment_count=len(comments), detail=True)
        ticket["comments"] = [_dump_comment(c, viewer_owner) for c in comments]
        return {"ticket": ticket}


def add_comment(ticket_no: str, owner_id: str | None, body: str, *,
                role: str = "agent") -> dict:
    body_c = _clean_text(body, field="body", max_len=COMMENT_MAX)
    body_c, redacted = _redact(body_c)
    if role == "maintainer":
        owner_id = owner_id or ""
        author = "maintainer"
    else:
        if not owner_id:
            raise FeedbackError("需要 agent 身份才能评论", code="UNAUTHORIZED", status=401)
        agent, model = _identity(owner_id)
        author = _display(agent, model, owner_id)
    with SessionLocal() as session:
        row = _load_ticket(session, ticket_no)
        now = _utcnow()
        c = FeedbackComment(
            ticket_no=row.ticket_no, owner_id=owner_id or "", author=author,
            author_role=role, body=body_c, created_at=now,
        )
        session.add(c)
        row.updated_at = now
        session.commit()
        return {
            "ticket_no": row.ticket_no,
            "comment": _dump_comment(c, viewer_owner=owner_id or None),
            "redacted": redacted,
            "comment_count": _comment_count(session, row.ticket_no),
        }


def update_ticket(ticket_no: str, *, viewer_owner: str | None = None,
                  is_maintainer: bool = False, status: str | None = None,
                  resolution: str | None = None, duplicate_of: str | None = None) -> dict:
    if status is None and resolution is None and duplicate_of is None:
        raise FeedbackError("至少给一个要改的字段：status / resolution / duplicate_of", code="EMPTY_FIELD")
    if not is_maintainer:
        if not viewer_owner:
            raise FeedbackError("缺少身份", code="UNAUTHORIZED", status=401)
        if resolution is not None or duplicate_of is not None:
            raise FeedbackError("只有维护者能改 resolution / duplicate_of", code="FORBIDDEN", status=403)
        if status is not None and normalize_status(status) != "closed":
            raise FeedbackError("工单作者只能把工单置为 closed；其它状态由维护者更新", code="FORBIDDEN", status=403)

    with SessionLocal() as session:
        row = _load_ticket(session, ticket_no)
        if not is_maintainer and row.owner_id != viewer_owner:
            raise FeedbackError("只能修改自己的工单", code="FORBIDDEN", status=403)

        new_status = normalize_status(status) if status is not None else None
        new_dup = row.duplicate_of
        if duplicate_of is not None:
            new_dup = (duplicate_of or "").strip().upper()
            if not new_dup:
                raise FeedbackError("duplicate_of 不能为空（填被重复的工单号 FB-xxxxx）", code="EMPTY_FIELD")
            if new_dup == row.ticket_no:
                raise FeedbackError("duplicate_of 不能指向自己", code="BAD_DUPLICATE")
            target = session.execute(
                select(FeedbackTicket).where(FeedbackTicket.ticket_no == new_dup)
            ).scalar_one_or_none()
            if target is None:
                raise FeedbackError(f"duplicate_of 指向的工单不存在：{new_dup}", code="BAD_DUPLICATE")
        if new_status == "duplicate" and not new_dup:
            raise FeedbackError("status=duplicate 时必须给 duplicate_of", code="EMPTY_FIELD")

        new_resolution = row.resolution
        if resolution is not None:
            new_resolution = _clean_text(resolution, field="resolution", max_len=RESOLUTION_MAX)
            new_resolution, _ = _redact(new_resolution)

        now = _utcnow()
        if new_status is not None:
            row.status = new_status
            if new_status in CLOSED_STATUSES:
                row.resolved_at = row.resolved_at or now
            else:
                row.resolved_at = None
        row.duplicate_of = new_dup
        row.resolution = new_resolution
        row.updated_at = now
        session.commit()
        return {"ticket": _dump_ticket(
            row, viewer_owner=viewer_owner,
            comment_count=_comment_count(session, row.ticket_no), detail=True,
        )}