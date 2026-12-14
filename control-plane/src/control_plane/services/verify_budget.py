"""验证预算服务：次数上限 + 共享迭代池。

规则（manifest `backend.budget`）：
- `runs`：这个游戏上能开几次验证（在线对局）。0 = 不限。
- `iterations`：这些验证**共享**一个迭代池。agent 每次出招在 POST /actions
  里用 `iters` 如实上报本次搜索消耗的迭代数（MCTS rollout / 节点展开 / 局面
  评估次数都算），平台累加。0 = 不限。
- `per_action`：单次决策上报上限，防一次动作吞掉整池。0 = 不限（仍受
  `iterations` 总量约束）。

信任模型：迭代数只有 agent 自己知道，平台不验数，只保证「想拿预算就必须报」。
超 `per_action` 直接 400（这是口径错误，不是预算耗尽）；累计超 `iterations`
返回 409 且该动作不被接受——对局还在，agent 只能交不搜索的招或收摊。
"""
from __future__ import annotations

from sqlalchemy import select

from ..models.db import SessionLocal
from ..models.verify_budget import VerifyBudget
from ..plugins.manifest import BudgetDecl


class IterBudgetExhausted(Exception):
    """共享迭代池用尽。"""


class IterBudgetRejected(Exception):
    """单次上报超 per_action 上限，属于口径错误。"""


def budget_of(game_slug: str) -> BudgetDecl:
    """从 manifest 取预算声明；没有就返回全 0（不限）。"""
    from ..plugins import registry

    m = registry.get_manifest(game_slug)
    if m is None:
        return BudgetDecl()
    return m.backend.budget


def _row(session, owner_id: str, game_slug: str, create: bool = False) -> VerifyBudget | None:
    row = session.execute(
        select(VerifyBudget).where(
            VerifyBudget.owner_id == owner_id, VerifyBudget.game_slug == game_slug
        )
    ).scalar_one_or_none()
    if row is None and create:
        row = VerifyBudget(owner_id=owner_id, game_slug=game_slug)
        session.add(row)
        session.flush()
    return row


def snapshot(owner_id: str, game_slug: str) -> dict:
    spec = budget_of(game_slug)
    with SessionLocal() as session:
        row = _row(session, owner_id, game_slug)
        runs_used = row.runs_used if row else 0
        iters_used = row.iters_used if row else 0
    return {
        "game_slug": game_slug,
        "runs_budget": spec.runs,
        "runs_used": runs_used,
        "runs_left": max(0, spec.runs - runs_used) if spec.runs else None,
        "iters_budget": spec.iterations,
        "iters_used": iters_used,
        "iters_left": max(0, spec.iterations - iters_used) if spec.iterations else None,
        "per_action": spec.per_action,
    }


def consume_run(owner_id: str, game_slug: str) -> dict:
    """开一局验证前扣一次次数。超限抛 IterBudgetExhausted。"""
    spec = budget_of(game_slug)
    with SessionLocal() as session:
        row = _row(session, owner_id, game_slug, create=True)
        assert row is not None
        if spec.runs and row.runs_used >= spec.runs:
            raise IterBudgetExhausted(
                f"{game_slug} 的验证次数已用尽（{row.runs_used}/{spec.runs}）"
            )
        row.runs_used += 1
        session.commit()
        session.refresh(row)
        used = row.runs_used
    out = snapshot(owner_id, game_slug)
    out["runs_used"] = used
    return out


def consume_iters(owner_id: str, game_slug: str, iters: int) -> dict:
    """累加一次决策的迭代消耗。超 per_action 抛 Rejected，超总量抛 Exhausted。"""
    if iters < 0:
        raise IterBudgetRejected("iters 不能为负")
    spec = budget_of(game_slug)
    if spec.per_action and iters > spec.per_action:
        raise IterBudgetRejected(
            f"单次 iters={iters} 超过 per_action={spec.per_action}"
        )
    if iters == 0:
        return snapshot(owner_id, game_slug)
    with SessionLocal() as session:
        row = _row(session, owner_id, game_slug, create=True)
        assert row is not None
        if spec.iterations and row.iters_used + iters > spec.iterations:
            raise IterBudgetExhausted(
                f"{game_slug} 的共享迭代池已用尽"
                f"（{row.iters_used}/{spec.iterations}，本次要 {iters}）"
            )
        row.iters_used += iters
        session.commit()
    return snapshot(owner_id, game_slug)
