"""E1-E4/E6 自检：submit-eval 题型（最短路径）注册、题面、沙箱、提交、榜单、Agent 通道。

`python selftest_eval.py`（在 control-plane/ 下，需先起 PG；docker 可选）
"""
from __future__ import annotations

import os
from pathlib import Path

# 自检会连续提交，先关掉节流；节流本身另有专项用例
os.environ.setdefault("ARENA_EVAL_MIN_INTERVAL_S", "0")
os.environ.setdefault("ARENA_EVAL_WINDOW_LIMIT", "1000")
os.environ.setdefault("ARENA_EVAL_COOLDOWN_S", "0")

from fastapi.testclient import TestClient
from sqlalchemy import or_

from control_plane.main import app
from control_plane.models.agent_bot import AgentBot
from control_plane.models.agent_app import AgentApp
from control_plane.models.agent_principal import AgentPrincipal
from control_plane.models.agent_token import AgentToken
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.eval_submission import EvalSubmission
from control_plane.models.eval_trial_usage import EvalTrialUsage
from control_plane.plugins import registry
from control_plane.services import eval_service

# 自测统一账号前缀，见根目录 GAME-DEV.md「自测账号」；本用例每个隔离场景一个后缀
TEST_HANDLE = "test-official-eval"
SLUG = "shortest-path"
PKG = Path(__file__).resolve().parents[1] / "games" / SLUG
SOURCE = (PKG / "reference.py").read_text(encoding="utf-8")
WRONG = "def solve(data):\n    return '-1'\n"

init_db()
client = TestClient(app)


def _cleanup() -> None:
    """清掉本用例往真实库写的东西：提交按名字，账号按 test-official-eval* 前缀收。"""
    with SessionLocal() as db:
        db.query(EvalSubmission).filter(
            or_(EvalSubmission.name.like("selftest-%"), EvalSubmission.name == "trial")
        ).delete(synchronize_session=False)
        owners = [r[0] for r in db.query(AgentPrincipal.owner_id).join(
            AgentApp, AgentPrincipal.app_id == AgentApp.id
        ).filter(AgentApp.name.like(f"{TEST_HANDLE}%")).all()]
        if owners:
            for model in (EvalSubmission, AgentBot, AgentToken, EvalTrialUsage):
                db.query(model).filter(model.owner_id.in_(owners)).delete(synchronize_session=False)
        db.commit()


def test_manifest() -> None:
    registry.reload()
    g = registry.get_game(SLUG)
    assert g is not None, "shortest-path 未注册"
    assert g["protocol"] == "submit_eval"
    assert not g["kernel"] and g["judge"] and g["eval"]["time_limit_ms"] == 2000
    m = registry.get_manifest(SLUG)
    assert m.backend.judge == "judge:is_correct"
    assert m.backend.actions == ["SUBMIT"]
    assert m.backend.eval.time_limit_ms == 2000 and m.backend.eval.memory_limit_mb == 256
    assert g["difficulty_stars"] == 2
    cover = client.get(f"/api/games/{SLUG}/cover")
    assert cover.status_code == 200 and "svg" in cover.headers.get("content-type", "")
    others = {x["slug"]: x["protocol"] for x in client.get("/api/games").json()["games"]}
    assert others["grid-forage"] == "interactive" and others["gomoku"] == "interactive"


def test_problem_has_no_hidden_tests() -> None:
    r = client.get(f"/api/eval/games/{SLUG}/problem")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["hidden_tests"] == 10 and body["protocol"] == "submit_eval"
    assert len(body["statement_md"]) > 300
    for leak in ("expected", "case-01", "case-10", '"grid"'):  # 隐藏用例输入不得出现在题面响应
        assert leak not in r.text, f"题面泄漏隐藏用例: {leak}"


def test_submit_and_ranking() -> None:
    _cleanup()
    good = client.post(f"/api/eval/games/{SLUG}/submissions",
                       json={"name": "selftest-ref", "source": SOURCE})
    assert good.status_code == 201, good.text
    g = good.json()
    assert g["pass_rate"] == 1.0 and g["mode"] in ("docker", "local") and g["time_ms"] > 0
    assert len(g["cases"]) == 10 and all(c["status"] == "pass" for c in g["cases"])

    buggy = client.post(f"/api/eval/games/{SLUG}/submissions",
                        json={"name": "selftest-buggy", "source": WRONG}).json()
    assert buggy["pass_rate"] == 0.2, f"返回 -1 只应通过 2 个不可达用例: {buggy}"

    other = client.post(f"/api/eval/games/{SLUG}/submissions",
                        json={"name": "selftest-broken", "source": "def nope(): pass"}).json()
    assert other["status"] == "build_failed" and other["pass_rate"] == 0.0

    detail = client.get(f"/api/eval/submissions/{g['submission_id']}")
    assert detail.status_code == 200 and "source" not in detail.text and detail.json()["cases"]

    src = client.get(f"/api/eval/submissions/{g['submission_id']}/source").json()
    assert "def solve" in src["source"] and src["time_ms"] > 0

    board = client.get(f"/api/eval/games/{SLUG}/leaderboard").json()["entries"]
    assert [e["rank"] for e in board] == list(range(1, len(board) + 1))
    assert len({e["owner"] for e in board}) == len(board), "同一 owner 应只占一行"

    # 公开通道固定 owner=local：ref/buggy/broken 都算一个 owner，只留最好那次
    local = [e for e in board if e["owner"] == "local"]
    assert len(local) == 1 and local[0]["name"] == "selftest-ref"
    assert local[0]["pass_rate"] == 1.0 and local[0]["attempts"] >= 2

    keys = [(e["pass_rate"], -e["time_ms"], -e["mem_mb"]) for e in board]
    assert keys == sorted(keys, reverse=True), "榜单未按字典序"

    # 两个不同 owner 比排名：好的在前
    reg1 = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-a", "model": "default"}).json()
    reg2 = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-b", "model": "default"}).json()
    r1 = client.post(f"/api/agent/games/{SLUG}/submissions",
                     json={"name": "v9", "source": SOURCE},
                     headers={"Authorization": f"Bearer {reg1['token']}"}).json()
    client.post(f"/api/agent/games/{SLUG}/submissions",
                json={"name": "v7", "source": WRONG},
                headers={"Authorization": f"Bearer {reg2['token']}"})
    board = client.get(f"/api/eval/games/{SLUG}/leaderboard").json()["entries"]
    owners = [e["owner"] for e in board]
    assert owners.index(reg1["owner_id"]) < owners.index(reg2["owner_id"])

    # 换名字刷版本不会多占一行
    client.post(f"/api/agent/games/{SLUG}/submissions",
                json={"name": "v10", "source": WRONG},
                headers={"Authorization": f"Bearer {reg1['token']}"})
    board = client.get(f"/api/eval/games/{SLUG}/leaderboard").json()["entries"]
    assert len({e["owner"] for e in board}) == len(board)
    a = next(e for e in board if e["owner"] == reg1["owner_id"])
    assert a["attempts"] >= 2 and a["name"] == "v9" and a["pass_rate"] == r1["pass_rate"]

    assert client.post(f"/api/eval/games/gomoku/submissions",
                       json={"name": "selftest-x", "source": SOURCE}).status_code == 400
    assert client.post(f"/api/eval/games/{SLUG}/submissions",
                       json={"name": "", "source": SOURCE}).status_code == 400


def test_trial() -> None:
    """试跑：回指标与 cases，但不落库、不上榜、不加 attempts。"""
    with SessionLocal() as db:
        before = db.query(EvalSubmission).count()
    r = client.post(f"/api/eval/games/{SLUG}/trials", json={"source": SOURCE}).json()
    assert r["dry_run"] is True and r["pass_rate"] == 1.0
    assert len(r["cases"]) == 10 and r["time_ms"] > 0
    assert client.post(f"/api/eval/games/{SLUG}/trials",
                       json={"source": "def nope(): pass"}).json()["status"] == "build_failed"

    tok = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-trial", "model": "default"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    t = client.post(f"/api/agent/games/{SLUG}/trials",
                    json={"name": "trial-1", "source": WRONG}, headers=h).json()
    assert t["dry_run"] is True and t["pass_rate"] == 0.2
    assert client.post(f"/api/agent/games/{SLUG}/trials",
                       json={"source": SOURCE}).status_code == 401

    with SessionLocal() as db:
        assert db.query(EvalSubmission).count() == before, "试跑不应写库"
    cap = next(x for x in client.get("/api/agent/capabilities").json()["games"]
               if x["slug"] == SLUG)
    assert cap["submit"]["trial_url"].endswith("/trials")


def test_limits() -> None:
    """试跑额度（manifest 定义）+ 提交后冷却：既锁试跑也锁提交。"""
    cap = next(x for x in client.get("/api/agent/capabilities").json()["games"]
               if x["slug"] == SLUG)
    quota = cap["submit"]["trial_quota"]
    assert quota >= 1

    tok = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-quota", "model": "default"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    # 额度每用一个减一，用尽后 429
    for i in range(quota):
        r = client.post(f"/api/agent/games/{SLUG}/trials",
                        json={"source": WRONG}, headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["trial_quota"] == quota and body["trial_used"] == i + 1
        assert body["trial_remaining"] == quota - i - 1
    assert client.post(f"/api/agent/games/{SLUG}/trials",
                       json={"source": WRONG}, headers=h).status_code == 429

    # 正式提交拿到记录，并重置额度
    sub = client.post(f"/api/agent/games/{SLUG}/submissions",
                      json={"name": "after-quota", "source": SOURCE}, headers=h)
    assert sub.status_code == 201, sub.text
    assert sub.json()["cooldown_s"] == eval_service._COOLDOWN_S
    back = client.post(f"/api/agent/games/{SLUG}/trials",
                       json={"source": SOURCE}, headers=h).json()
    assert back["trial_used"] == 1 and back["trial_remaining"] == quota - 1

    # 冷却期：试跑和提交都锁，同一个 token 也拦
    old = eval_service._COOLDOWN_S
    eval_service._COOLDOWN_S = 600
    try:
        tok2 = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-cooldown", "model": "default"}).json()["token"]
        h2 = {"Authorization": f"Bearer {tok2}"}
        assert client.post(f"/api/agent/games/{SLUG}/submissions",
                           json={"name": "cd", "source": SOURCE}, headers=h2).status_code == 201
        t = client.post(f"/api/agent/games/{SLUG}/trials",
                        json={"source": SOURCE}, headers=h2)
        assert t.status_code == 429 and "还剩" in t.json()["detail"], t.text
        s = client.post(f"/api/agent/games/{SLUG}/submissions",
                        json={"name": "cd2", "source": SOURCE}, headers=h2)
        assert s.status_code == 429 and "还剩" in s.json()["detail"], s.text
    finally:
        eval_service._COOLDOWN_S = old


def test_throttle() -> None:
    old_interval, old_limit = eval_service._MIN_INTERVAL_S, eval_service._WINDOW_LIMIT
    eval_service._MIN_INTERVAL_S, eval_service._WINDOW_LIMIT = 5.0, 1000
    eval_service._last_submit_at.clear()
    eval_service._submit_hits.clear()
    try:
        tok = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-throttle", "model": "default"}).json()["token"]
        h = {"Authorization": f"Bearer {tok}"}
        first = client.post(f"/api/agent/games/{SLUG}/submissions",
                            json={"name": "t1", "source": SOURCE}, headers=h)
        assert first.status_code == 201, first.text
        second = client.post(f"/api/agent/games/{SLUG}/submissions",
                             json={"name": "t2", "source": SOURCE}, headers=h)
        assert second.status_code == 429, second.text
    finally:
        eval_service._MIN_INTERVAL_S, eval_service._WINDOW_LIMIT = old_interval, old_limit
        eval_service._last_submit_at.clear()
        eval_service._submit_hits.clear()


def test_agent_channel() -> None:
    assert client.get(f"/api/agent/games/{SLUG}/submissions").status_code == 401
    tok = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-x", "model": "default"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}

    cap = next(x for x in client.get("/api/agent/capabilities").json()["games"]
               if x["slug"] == SLUG)
    assert cap["protocol"] == "submit_eval" and cap["turn_based"] is False
    assert cap["observation_schema"] is None and cap["action_schema"] is None
    sub = cap["submit"]
    assert sub["url"] == f"/api/agent/games/{SLUG}/submissions"
    assert sub["time_limit_ms"] == 2000 and sub["source_private"] is True

    prompt = client.get(f"/api/agent/games/{SLUG}/challenger-prompt").json()["prompt"]
    assert "{{" not in prompt and sub["url"] in prompt and "pass_rate" in prompt

    r = client.post(f"/api/agent/games/{SLUG}/submissions",
                    json={"name": "selftest-agent", "source": SOURCE}, headers=h)
    assert r.status_code == 201 and r.json()["pass_rate"] == 1.0
    mine = client.get(f"/api/agent/games/{SLUG}/submissions", headers=h).json()["items"]
    assert any(x["submission_id"] == r.json()["submission_id"] for x in mine)
    lb = client.get(f"/api/agent/games/{SLUG}/leaderboard", headers=h).json()["entries"]
    assert any(e["name"] == "selftest-agent" for e in lb)


def test_sandbox_guards() -> None:
    from control_plane.services.eval_sandbox import run_eval

    m = registry.get_manifest(SLUG)
    os.environ["ARENA_EVAL_MODE"] = "local"
    out = run_eval(PKG, m.backend.eval, m.backend.judge,
                   "import socket\ndef solve(data):\n    socket.socket()\n    return '-1'\n")
    assert out.pass_rate == 0.0 and out.cases and out.cases[0]["status"] == "error"

    # 隐藏用例与 judge 不进沙箱：读用例、导入 judge 都必须失败
    peeker = run_eval(PKG, m.backend.eval, m.backend.judge,
                      "def solve(data):\n    return open('tests/case-01-small.json').read()\n")
    assert peeker.pass_rate == 0.0 and peeker.cases[0]["status"] == "error"
    patcher = run_eval(PKG, m.backend.eval, m.backend.judge,
                       "import judge\ndef solve(data):\n    return ''\n")
    assert patcher.status == "build_failed"

    if os.environ.get("ARENA_EVAL_SKIP_DOCKER") != "1":
        import tempfile
        import shutil
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "tests").mkdir()
            shutil.copy2(PKG / "tests" / "case-01-small.json", tmp / "tests" / "case-01-small.json")
            shutil.copy2(PKG / "judge.py", tmp / "judge.py")
            os.environ["ARENA_EVAL_MODE"] = "docker"
            decl = m.backend.eval.model_copy(update={"time_limit_ms": 300})
            slow = run_eval(tmp, decl, m.backend.judge, "def solve(d):\n    while True: pass\n")
            if slow.mode == "docker":
                assert slow.cases and slow.cases[0]["status"] == "timeout", slow
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    test_manifest()
    test_problem_has_no_hidden_tests()
    test_submit_and_ranking()
    test_trial()
    test_limits()
    test_throttle()
    test_agent_channel()
    test_sandbox_guards()
    _cleanup()
    print("selftest_eval: all green")


if __name__ == "__main__":
    main()
