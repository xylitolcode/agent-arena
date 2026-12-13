"""T3-3 自检：POST /api/challenge 发起对局，返回结果与 replay 引用。

`uv run python selftest_challenge.py`（在 control-plane/ 下）
"""
import os

from fastapi.testclient import TestClient

from control_plane.main import app

client = TestClient(app)


def main() -> None:
    r = client.post("/api/challenge", json={
        "baseline": "tier2_heuristic",
        "opponent": "tier0_random",
        "affect_ladder": False,
    })
    assert r.status_code == 200, r.text
    body = r.json()
    print("match:", body)

    assert body["match_id"] and body["replay_key"].startswith("matches/")
    assert len(body["scores"]) == 2
    assert body["outcomes"][0] in ("win", "loss", "draw", "timeout", "crash")

    # replay 文件已落盘
    replay_path = os.path.join(os.path.dirname(__file__), body["replay_key"])
    assert os.path.exists(replay_path), replay_path

    # 未知档位 → 400
    bad = client.post("/api/challenge", json={"baseline": "no_such_bot"})
    assert bad.status_code == 400, bad.status_code

    print("OK: 接口发起对局，返回 match_id/结果/replay 引用，非法档位 400")


if __name__ == "__main__":
    main()
