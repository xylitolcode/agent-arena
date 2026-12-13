"""回放本体自检：GET /api/replays/{match_id}/content 返回 arena-replay 全文，404。

`uv run python selftest_replay_content.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

init_db()
client = TestClient(app)


def main() -> None:
    r = client.post("/api/challenge", json={
        "baseline": "tier1_rule", "opponent": "tier0_random", "affect_ladder": False,
    })
    assert r.status_code == 200, r.text
    mid = r.json()["match_id"]

    c = client.get(f"/api/replays/{mid}/content")
    assert c.status_code == 200, c.text
    body = c.json()
    assert body["format"] == "arena-replay"
    assert "turns" in body and "results" in body and "seed" in body
    assert isinstance(body["turns"], list) and len(body["turns"]) >= 1

    # 终局帧：否则回放停在最后一手之前
    assert "final" in body and body["final"]["obs"], "缺终局帧 final"
    last_turn_visible = body["turns"][-1]["obs"][0]["visible"]
    final_visible = body["final"]["obs"][0]["visible"]
    assert final_visible != last_turn_visible, "终局帧应与最后一手前的局面不同"
    assert body["final"]["t"] >= body["turns"][-1]["t"]

    # 元数据端点仍在
    m = client.get(f"/api/replays/{mid}")
    assert m.status_code == 200

    # 不存在 404
    miss = client.get("/api/replays/nope00000000/content")
    assert miss.status_code == 404 and miss.json()["detail"] == "replay not found"

    print("turns:", len(body["turns"]), "results:", body["results"]["scores"])
    print("OK: 回放本体全文可取，含 turns/results，404 正确")


if __name__ == "__main__":
    main()
