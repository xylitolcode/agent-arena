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
ILLEGAL_RATE_THRESHOLD = 0.2  # 单座非法动作率越阈标 suspect（单机基线阈值）


def scan_records(match_id: str, turns: list[dict]) -> list[dict]:
    """从对局回放 turns[].actions（含 seat/status）统计非法动作，越阈落 flag。

    status=illegal 记 illegal_action；非法率 >= 阈值记 illegal_rate。返回新 flag。
    """
    stats: dict[int, dict] = {}
    for t in turns:
        for r in t.get("actions", []):
            seat = r["seat"]
            s = stats.setdefault(seat, {"illegal": 0, "total": 0})
            s["total"] += 1
            if r.get("status") == "illegal":
                s["illegal"] += 1

    flags = []
    for seat, s in sorted(stats.items()):
        total, illegal = s["total"], s["illegal"]
        rate = round(illegal / total, 3) if total else 0.0
        if illegal >= 1:
            flags.append(raise_flag(
                match_id, seat, "illegal_action",
                f"seat{seat} 出现 {illegal} 次非法动作",
                {"illegal": illegal, "total": total, "rate": rate},
            ))
        if rate >= ILLEGAL_RATE_THRESHOLD:
            flags.append(raise_flag(
                match_id, seat, "illegal_rate",
                f"seat{seat} 非法动作率 {rate} 越阈 {ILLEGAL_RATE_THRESHOLD}",
                {"illegal": illegal, "total": total, "rate": rate},
            ))
    return flags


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
