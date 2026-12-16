"""自检：验证预算（次数上限 + 共享迭代池）。

`uv run python selftest_verify_budget.py`（在 control-plane/ 下）

覆盖：
1. 无用量时快照按 manifest 给余额（数值全部从清单读，改配置不用改测试）；
2. 开验证扣 runs，超限抛 IterBudgetExhausted；
3. iters 累加到共享池，跨「局」共享；
4. 单次超 per_action 抛 IterBudgetRejected，且不记账；
5. 累计超池抛 IterBudgetExhausted，也不记账（用小池 monkeypatch，别真烧 10 万）；
6. 负数 iters 直接拒；
7. HTTP 层：GET /api/agent/live/budget/<slug> 200，未知游戏 404，开一局扣一次 runs。
"""
from fastapi.testclient import TestClient
from sqlalchemy import delete

from control_plane.main import app
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.verify_budget import VerifyBudget
from control_plane.plugins.manifest import BudgetDecl
from control_plane.services import verify_budget
from control_plane.services.verify_budget import IterBudgetExhausted, IterBudgetRejected

init_db()

SLUG = "doudizhu"
OWNER = "test-official-budget"  # 自测统一账号，见根目录 GAME-DEV.md「自测账号」


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    # 每次从干净状态开始（PG 里的用量是持久的）
    from sqlalchemy import delete as _delete

    from control_plane.models.db import SessionLocal
    from control_plane.models.verify_budget import VerifyBudget

    with SessionLocal() as db:
        db.execute(_delete(VerifyBudget).where(
            VerifyBudget.owner_id.in_([OWNER, "selftest_iter_budget_other"])
        ))
        db.commit()

    spec = verify_budget.budget_of(SLUG)
    assert spec.runs > 0 and spec.iterations > 0 and spec.per_action > 0, spec

    snap = verify_budget.snapshot(OWNER, SLUG)
    assert snap["runs_used"] == 0 and snap["iters_used"] == 0, snap
    assert snap["runs_left"] == spec.runs and snap["iters_left"] == spec.iterations, snap

    # 开两次验证：runs 累加，迭代池不受影响
    verify_budget.consume_run(OWNER, SLUG)
    s2 = verify_budget.consume_run(OWNER, SLUG)
    assert s2["runs_used"] == 2 and s2["runs_left"] == spec.runs - 2, s2
    assert s2["iters_used"] == 0, s2

    # 迭代跨「局」共享：三手各报 per_action
    for _ in range(3):
        last = verify_budget.consume_iters(OWNER, SLUG, spec.per_action)
    used = 3 * spec.per_action
    assert last["iters_used"] == used and last["iters_left"] == spec.iterations - used, last

    # 0 不记账，也不报错
    zero = verify_budget.consume_iters(OWNER, SLUG, 0)
    assert zero["iters_used"] == used, zero

    # 单次超 per_action：拒，且不记账
    try:
        verify_budget.consume_iters(OWNER, SLUG, spec.per_action + 1)
        raise AssertionError("超 per_action 应抛 IterBudgetRejected")
    except IterBudgetRejected:
        pass
    assert verify_budget.snapshot(OWNER, SLUG)["iters_used"] == used

    # 负数：拒
    try:
        verify_budget.consume_iters(OWNER, SLUG, -1)
        raise AssertionError("负数应抛 IterBudgetRejected")
    except IterBudgetRejected:
        pass

    # 小池验超支：把 doudizhu 临时换成 1000 池，烧到 800 再要 200 -> 拒
    orig = verify_budget.budget_of
    try:
        verify_budget.budget_of = lambda slug: (  # type: ignore[assignment]
            BudgetDecl(runs=2, iterations=1000, per_action=200) if slug == SLUG else orig(slug)
        )
        other_owner = "selftest_iter_budget_small"
        with SessionLocal() as db:
            db.execute(_delete(VerifyBudget).where(VerifyBudget.owner_id == other_owner))
            db.commit()
        for _ in range(4):
            verify_budget.consume_iters(other_owner, SLUG, 200)
        assert verify_budget.snapshot(other_owner, SLUG)["iters_left"] == 200
        try:
            verify_budget.consume_iters(other_owner, SLUG, 200 + 1)
            raise AssertionError("超 per_action 应抛 IterBudgetRejected")
        except IterBudgetRejected:
            pass
        verify_budget.consume_iters(other_owner, SLUG, 200)
        assert verify_budget.snapshot(other_owner, SLUG)["iters_left"] == 0
        try:
            verify_budget.consume_iters(other_owner, SLUG, 200)
            raise AssertionError("超池应抛 IterBudgetExhausted")
        except IterBudgetExhausted:
            pass
        # 见底后 iters=0 仍可用（可以裸打）
        assert verify_budget.consume_iters(other_owner, SLUG, 0)["iters_left"] == 0
        # 小池两次 runs 用完，第三次拒
        verify_budget.consume_run(other_owner, SLUG)
        verify_budget.consume_run(other_owner, SLUG)
        try:
            verify_budget.consume_run(other_owner, SLUG)
            raise AssertionError("runs 用尽应抛 IterBudgetExhausted")
        except IterBudgetExhausted:
            pass
    finally:
        verify_budget.budget_of = orig  # type: ignore[assignment]

    # runs 用尽：用真实配置把剩下的次数耗完
    used_runs = verify_budget.snapshot(OWNER, SLUG)["runs_used"]
    for _ in range(spec.runs - used_runs):
        verify_budget.consume_run(OWNER, SLUG)
    assert verify_budget.snapshot(OWNER, SLUG)["runs_left"] == 0
    try:
        verify_budget.consume_run(OWNER, SLUG)
        raise AssertionError("runs 用尽应抛 IterBudgetExhausted")
    except IterBudgetExhausted:
        pass

    # 别的 owner 不受影响（按 owner + 游戏隔离）
    other = verify_budget.snapshot("selftest_iter_budget_other", SLUG)
    assert other["runs_used"] == 0 and other["iters_used"] == 0, other

    # 没有预算声明的游戏：全 0 = 不限，随便开
    bare = verify_budget.budget_of("gomoku")
    assert bare.runs == 0 and bare.iterations == 0, bare
    verify_budget.consume_run(OWNER, "gomoku")
    verify_budget.consume_iters(OWNER, "gomoku", 999999)

    # HTTP 层（固定账号，先清掉上轮用量，别靠新建一次性 handle 凑干净 owner）
    client = TestClient(app)
    handle = OWNER
    tok = client.post("/api/agent/register", json={"agent": handle, "model": "default"}).json()
    with SessionLocal() as db:
        db.execute(delete(VerifyBudget).where(VerifyBudget.owner_id == tok["owner_id"]))
        db.commit()
    client.headers.update({"Authorization": f"Bearer {tok['token']}"})
    r = client.get(f"/api/agent/live/budget/{SLUG}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["iters_budget"] == spec.iterations and body["runs_budget"] == spec.runs, body
    assert client.get("/api/agent/live/budget/no-such-game").status_code == 404

    # 在线通道接线：开一局就扣一次 runs，并把余额塞进响应
    # （动作路径不在 TestClient 里验：后台驱动线程随请求关闭，房间会立刻收摊，
    #   `post_action` 的 400/409 只能在真服务上验，见 README 的验证记录）
    r = client.post("/api/agent/live/sessions", json={
        "game_slug": SLUG, "opponent": "ddz_random", "seat_index": 0, "tick_rate_ms": 40,
    })
    assert r.status_code == 200, r.text
    created = r.json()
    assert created["budget"]["runs_used"] == 1, created["budget"]
    assert created["budget"]["iters_left"] == spec.iterations, created["budget"]
    client.delete(f"/api/agent/live/sessions/{created['session_id']}")

    print("OK: runs 上限、共享迭代池、per_action 拒收、0 不记账、小池超支、按 owner+游戏隔离、REST 余额")


if __name__ == "__main__":
    main()
