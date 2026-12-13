"""T4-3 自检：GET /api/ladder 排名；affect_ladder=true 更新榜单，false 不变。

`uv run python selftest_ladder_api.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app

client = TestClient(app)


def main() -> None:
    # affect_ladder=false：不落 ELO，rating 为 None
    r0 = client.post("/api/challenge", json={
        "baseline": "tier1_rule", "opponent": "tier0_random", "affect_ladder": False,
    })
    assert r0.status_code == 200, r0.text
    assert r0.json()["rating"] is None

    # affect_ladder=true：走 ELO，返回双方更新后 rating
    r1 = client.post("/api/challenge", json={
        "baseline": "tier2_heuristic", "opponent": "tier0_random", "affect_ladder": True,
    })
    assert r1.status_code == 200, r1.text
    body = r1.json()
    assert body["rating"] is not None
    assert "bot_a" in body["rating"] and "bot_b" in body["rating"]

    # 榜单接口：200，按 rating 降序
    rl = client.get("/api/ladder")
    assert rl.status_code == 200, rl.text
    entries = rl.json()["entries"]
    ratings = [e["rating"] for e in entries]
    assert ratings == sorted(ratings, reverse=True), "应按 rating 降序"
    assert any(e["bot_name"] == "tier2_heuristic" for e in entries), "上榜应含挑战者"

    print("entries:", [(e["rank"], e["bot_name"], e["rating"], e["played"]) for e in entries])
    print("OK: 榜单降序返回，affect_ladder=true 更新榜单，false 不变")


if __name__ == "__main__":
    main()
