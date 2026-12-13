"""目录枚举自检：GET /api/games、GET /api/opponents；未知游戏 400。

`uv run python selftest_catalog.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app

client = TestClient(app)


def main() -> None:
    r = client.get("/api/games")
    assert r.status_code == 200, r.text
    games = r.json()["games"]
    assert games, "games 清单为空"
    gf = next((g for g in games if g["slug"] == "grid-forage"), None)
    assert gf is not None, "缺少 grid-forage"
    assert {"slug", "name", "ruleset_version", "min_players", "max_players", "status"} <= set(gf)

    ro = client.get("/api/opponents", params={"game": "grid-forage"})
    assert ro.status_code == 200, ro.text
    opps = ro.json()["opponents"]
    names = [o["name"] for o in opps]
    assert names == ["tier0_random", "tier1_rule", "tier2_heuristic"], names
    assert any(o["is_default"] for o in opps), "应有默认对手"
    assert all(o["kind"] == "baseline" for o in opps)

    rb = client.get("/api/opponents", params={"game": "no-such-game"})
    assert rb.status_code == 400, rb.status_code

    print("games:", [g["slug"] for g in games])
    print("opponents:", names)
    print("OK: games/opponents 枚举返回，未知游戏 400")


if __name__ == "__main__":
    main()
