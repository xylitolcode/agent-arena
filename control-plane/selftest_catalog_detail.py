"""游戏库分类与二级详情自检：GET /api/games 带 category/tags、GET /api/games/{slug} 一次拿全。

`uv run python selftest_catalog_detail.py`（在 control-plane/ 下）。
只读，不写库，不碰榜单。
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.plugins import registry

client = TestClient(app)

# 约定分类；新增游戏时这里要一起扩，否则前端归到「其他」
KNOWN_CATEGORIES = {"card", "board", "grid", "algo", "other"}


def main() -> None:
    # 1) 清单里每个游戏都有分类，且落在约定集合内
    r = client.get("/api/games")
    assert r.status_code == 200, r.text
    games = r.json()["games"]
    assert games, "游戏清单为空"
    for g in games:
        cat = g["frontend"].get("category")
        assert cat, f"{g['slug']} 缺 frontend.category"
        assert cat in KNOWN_CATEGORIES, f"{g['slug']} 分类 {cat} 不在约定集合内"
        assert isinstance(g["frontend"].get("tags"), list), f"{g['slug']} tags 应为数组"
    by_cat: dict[str, list[str]] = {}
    for g in games:
        by_cat.setdefault(g["frontend"]["category"], []).append(g["slug"])
    print("分类分布:", by_cat)
    assert "card" in by_cat and "doudizhu" in by_cat["card"], "斗地主应归卡牌"
    assert "algo" in by_cat and len(by_cat["algo"]) >= 2, "算法题应至少两道归 algo"

    # 2) 单游戏详情：清单 + 内置对手一次拿全
    r2 = client.get("/api/games/doudizhu")
    assert r2.status_code == 200, r2.text
    body = r2.json()
    assert body["game"]["slug"] == "doudizhu"
    assert body["game"]["frontend"]["category"] == "card"
    assert body["game"]["min_players"] == 3 and body["game"]["max_players"] == 3
    names = [o["name"] for o in body["opponents"]]
    # 内置对手至少是清单声明的那三个；后续往包里加 promoted 基线不该打红这条
    assert names[:3] == ["ddz_random", "ddz_greedy", "ddz_planner"], names
    assert body["opponents"][0]["is_default"] is True
    print("斗地主详情: 对手", names, "预算", body["game"]["budget"])

    # 3) 评测型游戏详情：eval 声明完整，没有内置对手也不报错
    r3 = client.get("/api/games/pick-routes")
    assert r3.status_code == 200, r3.text
    ev = r3.json()["game"]["eval"]
    assert ev and ev["language"] == "python" and ev["time_limit_ms"] > 0
    assert r3.json()["opponents"] == []

    # 4) 未知道具：404 且文案点名
    r4 = client.get("/api/games/not-a-game")
    assert r4.status_code == 404, r4.text
    assert "not-a-game" in r4.json()["detail"]

    # 5) 主图路由没被详情路由抢掉
    r5 = client.get("/api/games/doudizhu/cover")
    assert r5.status_code == 200, r5.text
    assert r5.headers["content-type"].startswith("image/"), r5.headers

    # 6) 分类是清单声明，不是代码硬编码：改缓存即生效
    m = registry.get_manifest("gomoku")
    assert m is not None and m.frontend.category == "board"

    print("ALL GREEN: 分类下发 / 单游戏详情 / 404 / 主图路由 均正常")


if __name__ == "__main__":
    main()
