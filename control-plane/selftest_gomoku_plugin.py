"""G2/G1 自检：gomoku 插件注册、元数据下发、内核/内置 handler 反射、整局回放。

`uv run python selftest_gomoku_plugin.py`（在 control-plane/ 下）
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from arena_runner import InProcessBotClient, Seat, run_match

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.plugins import kernel_loader, registry

init_db()
client = TestClient(app)


def main() -> None:
    registry.reload()

    g = registry.get_game("gomoku")
    assert g is not None, "gomoku 未被扫描注册"
    assert g["difficulty_stars"] == 1
    assert g["time_limit_s"] == 1800
    assert g["default_config"]["size"] == 15
    assert len(g["actions"]) == 225 and g["actions"][0] == "A1" and g["actions"][-1] == "O15"
    assert g["frontend"]["board"] == "gomoku"
    assert g["frontend"]["viewer"] == "gomoku@1"
    assert g["frontend"]["cover"] == "assets/cover.svg"

    opp = {o["name"]: o["difficulty"] for o in registry.list_opponents("gomoku")}
    # 基线会追加转正挑战者（如 gomoku_marvis_v5），这里只卡三档基础档位都在
    assert {"gomoku_random": "easy", "gomoku_greedy": "medium",
            "gomoku_minimax": "hard"}.items() <= opp.items(), opp

    # HTTP 元数据与静态资源
    games = client.get("/api/games").json()["games"]
    view = next(x for x in games if x["slug"] == "gomoku")
    assert view["difficulty_stars"] == 1 and view["frontend"]["viewer"] == "gomoku@1"
    ro = client.get("/api/opponents?game=gomoku").json()["opponents"]
    assert {o["name"]: o["difficulty"] for o in ro} == opp

    cover = client.get("/api/games/gomoku/cover")
    assert cover.status_code == 200, cover.status_code
    assert "svg" in cover.headers.get("content-type", ""), cover.headers.get("content-type")

    pr = client.get("/api/agent/games/gomoku/challenger-prompt")
    assert pr.status_code == 200, pr.status_code
    prompt = pr.json()["prompt"]
    assert "{{" not in prompt, "提示词残留未替换占位符"
    assert "gomoku_random" in prompt and "H8" in prompt

    cap = next(x for x in client.get("/api/agent/capabilities").json()["games"] if x["slug"] == "gomoku")
    # 三档基础基线必须在列；转正挑战者会追加在后面，不卡全等
    assert {"gomoku_random", "gomoku_greedy", "gomoku_minimax"} <= set(cap["baseline_opponents"]), \
        cap["baseline_opponents"]
    assert cap["actions"]["values"][0] == "A1" and len(cap["actions"]["values"]) == 225
    assert cap["action_schema"]["properties"]["action"]["enum"][0] == "A1"

    # 内核与内置 handler 反射（本地模块文件，不走全局 sys.path）
    game, cfg = kernel_loader.load_game("gomoku")
    assert type(game).__name__ == "Gomoku", type(game).__name__
    assert cfg["size"] == 15 and cfg["max_ticks"] == 225 and cfg["game_version"] == "1.0.0"
    handlers = {}
    for b in registry.get_manifest("gomoku").backend.builtins:
        handlers[b.id] = kernel_loader.load_builtin_handler(b.handler, "gomoku")
        assert callable(handlers[b.id]), b.id

    # 整局：greedy(黑) vs minimax(白)，回放逐拍带棋盘与指纹
    seats = [
        Seat(InProcessBotClient(handlers["gomoku_greedy"]), name="gomoku_greedy", kind="baseline"),
        Seat(InProcessBotClient(handlers["gomoku_minimax"]), name="gomoku_minimax", kind="baseline"),
    ]
    out = run_match(game, 2026, cfg, seats, deadline_ms=50)
    replay, result = out.replay, out.result
    assert replay["gameVersion"] == "1.0.0" and replay["seed"] == 2026
    assert 0 < len(replay["turns"]) <= 225
    assert set(result["scores"]) <= {0, 1} and result["outcome"] in {"win", "loss", "draw"}
    last = replay["turns"][-1]
    assert len(last["obs"][0]["visible"]["board"]) == 15
    assert last["hash"] and out.outcomes[0] in {"win", "loss", "draw"}
    print(f"  match turns={len(replay['turns'])} scores={result['scores']} outcomes={out.outcomes}")

    # 同 seed 重跑，逐拍指纹一致
    out2 = run_match(game, 2026, cfg, [
        Seat(InProcessBotClient(handlers["gomoku_greedy"]), name="gomoku_greedy"),
        Seat(InProcessBotClient(handlers["gomoku_minimax"]), name="gomoku_minimax"),
    ], deadline_ms=50)
    assert [t["hash"] for t in replay["turns"]] == [t["hash"] for t in out2.replay["turns"]], "同 seed 回放指纹不一致"

    # 挑战接口按 game_slug 装载：gomoku 可跑，跨游戏档位拒绝
    ch = client.post("/api/challenge", json={
        "game_slug": "gomoku", "baseline": "gomoku_greedy", "opponent": "gomoku_random",
    })
    assert ch.status_code == 200, ch.text
    assert ch.json()["game_slug"] == "gomoku"
    body = client.get(f"/api/replays/{ch.json()['match_id']}/content")
    assert body.status_code == 200 and body.json()["turns"][0]["obs"][0]["visible"]["board"]
    bad = client.post("/api/challenge", json={"game_slug": "gomoku", "baseline": "tier1_rule"})
    assert bad.status_code == 400, bad.status_code

    print("games:", [x["slug"] for x in games])
    print("OK: gomoku 注册/元数据/cover/提示词/内核反射/整局回放与 seed 复现")


if __name__ == "__main__":
    main()
