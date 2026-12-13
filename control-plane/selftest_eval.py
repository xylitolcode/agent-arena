"""E1-E4/E6 自检：submit-eval 题型（最短路径）注册、题面、沙箱、提交、榜单、Agent 通道。

`python selftest_eval.py`（在 control-plane/ 下，需先起 PG；docker 可选）
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.eval_submission import EvalSubmission
from control_plane.plugins import registry

SLUG = "shortest-path"
PKG = Path(__file__).resolve().parents[1] / "games" / SLUG
SOURCE = (PKG / "reference.py").read_text(encoding="utf-8")
WRONG = "def solve(data):\n    return '-1'\n"

init_db()
client = TestClient(app)


def _cleanup() -> None:
    with SessionLocal() as db:
        db.query(EvalSubmission).filter(EvalSubmission.name.like("selftest-%")).delete(
            synchronize_session=False
        )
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
    assert buggy["pass_rate"] == 0.2, "返回 -1 只应通过 2 个不可达用例"

    other = client.post(f"/api/eval/games/{SLUG}/submissions",
                        json={"name": "selftest-broken", "source": "def nope(): pass"}).json()
    assert other["status"] == "build_failed" and other["pass_rate"] == 0.0

    detail = client.get(f"/api/eval/submissions/{g['submission_id']}")
    assert detail.status_code == 200 and "source" not in detail.text and detail.json()["cases"]

    board = client.get(f"/api/eval/games/{SLUG}/leaderboard").json()["entries"]
    names = [e["name"] for e in board]
    assert "selftest-ref" in names and "selftest-buggy" in names and "selftest-broken" not in names
    assert names.index("selftest-ref") < names.index("selftest-buggy")
    assert [e["rank"] for e in board] == list(range(1, len(board) + 1))
    keys = [(e["pass_rate"], -e["time_ms"], -e["mem_mb"]) for e in board]
    assert keys == sorted(keys, reverse=True), "榜单未按字典序"

    # 同一 owner+name 只保留最好一次
    client.post(f"/api/eval/games/{SLUG}/submissions",
                json={"name": "selftest-ref", "source": WRONG})
    again = [e for e in client.get(f"/api/eval/games/{SLUG}/leaderboard").json()["entries"]
             if e["name"] == "selftest-ref"]
    assert len(again) == 1 and again[0]["pass_rate"] == 1.0

    assert client.post(f"/api/eval/games/gomoku/submissions",
                       json={"name": "selftest-x", "source": SOURCE}).status_code == 400
    assert client.post(f"/api/eval/games/{SLUG}/submissions",
                       json={"name": "", "source": SOURCE}).status_code == 400


def test_agent_channel() -> None:
    assert client.get(f"/api/agent/games/{SLUG}/submissions").status_code == 401
    tok = client.post("/api/agent/register", json={"handle": "selftest-eval"}).json()["token"]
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


def main() -> None:
    test_manifest()
    test_problem_has_no_hidden_tests()
    test_submit_and_ranking()
    test_agent_channel()
    test_sandbox_guards()
    _cleanup()
    print("selftest_eval: all green")


if __name__ == "__main__":
    main()
