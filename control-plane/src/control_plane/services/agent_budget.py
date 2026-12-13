"""Agent 开发会话预算服务（MS-012）。

显式 start_session 后启用约束：时间窗到点拒绝新构建/试玩；对内置基线的
试玩局数占配额，bot-vs-bot duel 不计。无会话记录视为 legacy 开放，不拦旧流程。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from ..models.agent_budget import AgentBudget
from ..models.db import SessionLocal


class BudgetExhausted(Exception):
    """预算用尽：超时或试玩超支，路由映射 409。"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def start_session(owner_id: str, time_budget_s: int, trial_budget: int) -> dict:
    """开/重置一次开发会话预算。"""
    if time_budget_s < 0 or trial_budget < 0:
        raise ValueError("预算不能为负")
    now = _now()
    naive = now.replace(tzinfo=None)
    with SessionLocal() as session:
        row = session.execute(
            select(AgentBudget).where(AgentBudget.owner_id == owner_id)
        ).scalar_one_or_none()
        if row is None:
            row = AgentBudget(owner_id=owner_id)
            session.add(row)
        row.status = "active"
        row.started_at = naive
        row.deadline_at = (now + timedelta(seconds=time_budget_s)).replace(tzinfo=None)
        row.time_budget_s = time_budget_s
        row.trial_budget = trial_budget
        row.trials_used = 0
        session.commit()
        session.refresh(row)
        return _dump(row)


def get_session(owner_id: str) -> dict | None:
    with SessionLocal() as session:
        row = session.execute(
            select(AgentBudget).where(AgentBudget.owner_id == owner_id)
        ).scalar_one_or_none()
        return _dump(row) if row else None


def check_time(owner_id: str) -> None:
    """有活跃会话且已到点 -> BudgetExhausted；无记录放行。"""
    with SessionLocal() as session:
        row = session.execute(
            select(AgentBudget).where(AgentBudget.owner_id == owner_id)
        ).scalar_one_or_none()
        if row is None or row.status != "active":
            return
        if _now() >= _aware(row.deadline_at):
            row.status = "expired"
            session.commit()
            raise BudgetExhausted("开发时间预算已到点，请收口提交最终 bot")


def consume_trial(owner_id: str) -> None:
    """占一次内置基线试玩配额；有会话且超支 -> BudgetExhausted；无记录放行。"""
    with SessionLocal() as session:
        row = session.execute(
            select(AgentBudget).where(AgentBudget.owner_id == owner_id)
        ).scalar_one_or_none()
        if row is None or row.status != "active":
            return
        if row.trials_used >= row.trial_budget:
            raise BudgetExhausted("内置对手试玩次数已用尽")
        row.trials_used += 1
        session.commit()


def _dump(row: AgentBudget) -> dict:
    now = _now()
    remaining = max(0.0, (_aware(row.deadline_at) - now).total_seconds())
    expired = now >= _aware(row.deadline_at)
    return {
        "owner_id": row.owner_id,
        "status": "expired" if expired and row.status == "active" else row.status,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "deadline_at": row.deadline_at.isoformat() if row.deadline_at else None,
        "time_budget_s": row.time_budget_s,
        "remaining_s": int(remaining),
        "trial_budget": row.trial_budget,
        "trials_used": row.trials_used,
        "trials_left": max(0, row.trial_budget - row.trials_used),
        "expired": expired,
    }
