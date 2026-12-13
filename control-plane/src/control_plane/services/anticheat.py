"""反作弊服务：写 flag、复核列表、处置状态翻转。

检测钩子（T6-2）调 raise_flag 落库；复核后台调 list_flags / resolve。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select

from ..models.anticheat import AnticheatFlag
from ..models.db import SessionLocal

VALID_STATUS = {"pending", "confirmed", "cleared"}


def raise_flag(match_id: str, seat: int, reason: str, detail: str = "",
               evidence: dict | None = None) -> dict:
    """记录一条 suspect flag（pending）。"""
    with SessionLocal() as session:
        flag = AnticheatFlag(
            match_id=match_id,
            seat=seat,
            reason=reason,
            detail=detail,
            evidence=json.dumps(evidence or {}, ensure_ascii=False),
            status="pending",
        )
        session.add(flag)
        session.commit()
        session.refresh(flag)
        return _dump(flag)


def list_flags(status: str | None = None) -> list[dict]:
    """复核列表，可按 status 过滤；按创建时间倒序。"""
    with SessionLocal() as session:
        stmt = select(AnticheatFlag).order_by(AnticheatFlag.created_at.desc())
        if status:
            stmt = stmt.where(AnticheatFlag.status == status)
        rows = session.execute(stmt).scalars().all()
        return [_dump(f) for f in rows]


def resolve(flag_id: int, status: str) -> dict:
    """处置：confirmed（确认作弊）/ cleared（排除）。非法状态抛 ValueError。"""
    if status not in {"confirmed", "cleared"}:
        raise ValueError(f"非法处置状态: {status}")
    with SessionLocal() as session:
        flag = session.get(AnticheatFlag, flag_id)
        if flag is None:
            raise LookupError(f"flag 不存在: {flag_id}")
        flag.status = status
        flag.resolved_at = datetime.now(timezone.utc)
        session.commit()
        return _dump(flag)


def _dump(flag: AnticheatFlag) -> dict:
    return {
        "id": flag.id,
        "match_id": flag.match_id,
        "seat": flag.seat,
        "reason": flag.reason,
        "detail": flag.detail,
        "evidence": json.loads(flag.evidence or "{}"),
        "status": flag.status,
        "created_at": flag.created_at.isoformat() if flag.created_at else None,
        "resolved_at": flag.resolved_at.isoformat() if flag.resolved_at else None,
    }
