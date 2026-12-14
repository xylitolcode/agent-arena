"""showhand（五张梭哈）自检：内核规则、2/3 座对局、基线 bot、沙盘下发、平台无改动接入。

    uv run python selftest_showhand.py   （在 control-plane/ 下）
"""
from __future__ import annotations

import json
import os
import random

import selftest_clean
from control_plane.models.db import init_db
from control_plane.plugins import registry
from control_plane.plugins.kernel_loader import load_game
from control_plane.services import agent_match

selftest_clean.auto()

init_db()
OWNER = "test-official"
GAME = "showhand"


def test_manifest() -> None:
    m = registry.get_manifest(GAME)
    assert m is not None, f"{GAME} 没被扫描到（看启动日志是否跳过）"
    assert (m.backend.players.min, m.backend.players.max) == (2, 3), m.backend.players
    assert [b.id for b in m.backend.builtins] == [
        "showhand_random", "showhand_tight", "showhand_aggressive"
    ], [b.id for b in m.backend.builtins]
    view = registry._game_view(m)
    fe = view["frontend"]
    assert fe["sandbox"] and fe["sandbox"]["contract"] == "arena.sandbox@1", fe["sandbox"]
    assert not fe["board"], f"梭哈不该声明 board（沙盘自己画）：{fe['board']!r}"
    assert fe["slots"]["seats"] == "ffa", fe["slots"]
    assert fe["slots"]["sandbox"] is True, fe["slots"]
    print("  manifest: 2~3 座、三档基线、只声明 sandbox（board 空）下发正常")


def _engine():
    """load_game 返回 (kernel, config)；内核模块里另有 eval5/parse_card 这类函数级工具。"""
    import sys
    from control_plane.plugins.kernel_loader import load_game as _load

    k, cfg = _load(GAME)
    return k, cfg, sys.modules[type(k).__module__]


def test_kernel_rules() -> None:
    k, cfg, _mod = _engine()
    st = k.init(seed=11, config=cfg, seats=3)
    obs = k.observe(st, 0)
    you = obs["you"]
    assert len(you["hole"]) == 1 and len(you["up"]) == 1, you
    # 首街：明牌最大者先说话（to_act 必须是明牌最大那家）
    best = max(range(3), key=lambda i: (st.up[i][0] // 4, 3 - (st.up[i][0] % 4)))
    assert st.to_act == best, f"先手不是明牌最大者：to_act={st.to_act} best={best}"
    # 摊牌前暗牌只在自己视角里
    for other in (1, 2):
        other_obs = k.observe(st, other)
        assert other_obs["you"]["hole"] != you["hole"], "对手暗牌泄露了"
        assert other_obs["visible"]["players"][0]["cards"] == [], "开局不该有人的牌被亮出来"
    # 牌数推进：4 街走完每人 2 暗 3 明
    st2 = st
    guard = 0
    while st2.street < 4 and guard < 400:
        legal = k.observe(st2, st2.to_act)["legal_actions"]
        name = "CHECK" if "CHECK" in legal else ("CALL" if "CALL" in legal else legal[0])
        st2 = k.step(st2, [{"action": name}] * 3)
        guard += 1
    assert st2.street == 4, f"没走到摊牌 street={st2.street}"
    for i in range(3):
        assert len(st2.hole[i]) == 2 and len(st2.up[i]) == 3, (st2.hole[i], st2.up[i])
    print("  kernel: 1 暗 1 明开局、明牌最大者先手、暗牌不外泄、四街后 2 暗 3 明")


def test_eval() -> None:
    _k, _cfg, mod = _engine()
    sf = mod.eval5(tuple(mod.parse_card(c) for c in ["Ts", "Js", "Qs", "Ks", "As"]))
    wheel = mod.eval5(tuple(mod.parse_card(c) for c in ["As", "2d", "3c", "4h", "5s"]))
    assert sf[0] == 8 and sf > wheel, (sf, wheel)
    assert wheel[0] == 4 and wheel[1] == 5, wheel
    quads = mod.eval5(tuple(mod.parse_card(c) for c in ["9s", "9h", "9d", "9c", "2s"]))
    full = mod.eval5(tuple(mod.parse_card(c) for c in ["9s", "9h", "9d", "2c", "2s"]))
    assert quads > full, (quads, full)
    print("  eval: 同花顺 > 顺子(A2345 五高) / 四条 > 葫芦")


def test_match_2p_and_3p() -> None:
    for seats_n, label in ((2, "2 座"), (3, "3 座")):
        seats = [{"type": "baseline", "id": "showhand_tight" if i % 2 == 0 else "showhand_aggressive"}
                 for i in range(seats_n)]
        r = agent_match.create_match(seats=seats, game_slug=GAME, seed=2024,
                                     affect_ladder=False, owner_id=OWNER)
        assert len(r["scores"]) == seats_n, r["scores"]
        path = os.path.join(agent_match.MATCH_DIR, f"{r['match_id']}.json")
        with open(path, encoding="utf-8") as fh:
            replay = json.load(fh)
        assert replay["turns"] and len(replay["turns"][0]["obs"]) == seats_n, "回放座位数不对"
        print(f"  match({label}): {r['match_id']} turns={r['turns']} scores={r['scores']}")


def test_bots_legal() -> None:
    """三档基线必须只吐 legal_actions 里的动作（否则内核兜底成弃牌，等于 bot 罢工）。"""
    from control_plane.plugins.kernel_loader import load_builtin_handler

    k, cfg, _mod = _engine()
    rng = random.Random(5)
    handlers = [
        load_builtin_handler("bots:tier0_random", GAME),
        load_builtin_handler("bots:tier1_tight", GAME),
        load_builtin_handler("bots:tier2_aggressive", GAME),
    ]
    picked = 0
    showdowns = 0
    real_showdowns = 0
    for seed in (3, 4, 5):
        st = k.init(seed=seed, config=cfg, seats=3)
        for _ in range(240):
            if k.is_terminal(st):
                break
            if st.street == 4:  # 摊牌展示帧：全员没得选，step 一拍就开下一手
                showdowns += 1
                vis = k.observe(st, 0)["visible"]
                reveal = [len(p["cards"]) for p in vis["players"]]
                if vis["last_result"]["label"] == "fold":
                    assert max(reveal) == 0, f"弃牌收池不该亮牌：{reveal}"
                else:
                    assert max(reveal) == 5, f"摊牌帧没亮牌：{reveal}"
                    real_showdowns += 1
                st = k.step(st, [{"action": "STAY"}] * 3)
                continue
            seat = st.to_act
            obs = k.observe(st, seat)
            legal = obs["legal_actions"]
            assert legal and legal[0] != "STAY", legal
            act = handlers[seat % 3](obs, rng)
            name = act.get("action")
            assert name in legal, f"bot 吐了非法动作 {name}，legal={legal}"
            picked += 1
            st = k.step(st, [{"action": name}] * 3)
    assert picked > 0
    assert showdowns > 0, "整局没出现摊牌展示帧，观战/回放会看不到亮牌"
    print(f"  bots: 三档各出手，{picked} 步全在 legal_actions 内；结算展示帧 {showdowns} 次")


def test_showdown_frame() -> None:
    """每手结束要留一拍 street=showdown 的展示帧：真摊牌亮满 5 张，弃牌收池一张不亮。
    没有这一拍，观战和回放里「谁赢了什么牌」就只剩一行文字。"""
    k, cfg, _mod = _engine()
    st = k.init(seed=7, config=cfg, seats=3)
    real, folds = 0, 0
    for _ in range(400):
        if k.is_terminal(st):
            break
        if st.street == 4:
            vis = k.observe(st, 0)["visible"]
            players = vis["players"]
            if vis["last_result"]["label"] == "fold":
                folds += 1
                assert all(not p["cards"] for p in players), "弃牌收池不该亮牌"
            else:
                real += 1
                for p in players:
                    if p["folded"]:
                        assert not p["cards"], f"座位 {p['seat']} 弃了牌却亮牌"
                    else:
                        assert len(p["cards"]) == 5, f"座位 {p['seat']} 摊牌只有 {len(p['cards'])} 张"
            st = k.step(st, [{"action": "STAY"}] * 3)
            continue
        seat = st.to_act
        la = k.observe(st, seat)["legal_actions"]
        pick = "CALL" if "CALL" in la else ("CHECK" if "CHECK" in la else la[0])
        acts = [None] * 3
        acts[seat] = {"action": pick}
        st = k.step(st, acts)
    assert real > 0, "一直跟注居然没走到真摊牌"
    assert folds == 0, "一直跟注不该出现弃牌收池"
    print(f"  showdown: 展示帧 {real + folds} 次，真摊牌 {real} 次亮满 5 张、弃牌收池 {folds} 次一张不亮")


def test_live_three_seats() -> None:
    """实时通道：3 座能开房、座位落库、回合能推（这是「多 agent 在线对战」的主路径）。"""
    from control_plane.services import live_session

    s = live_session.create_session(
        game_slug=GAME,
        seats=["showhand_tight", "showhand_aggressive", "showhand_random"],
        owner_id=OWNER,
    )
    assert len(s["seats"]) == 3, s["seats"]
    assert s.get("game_slug") == GAME
    live_session.finish_session(s["session_id"])
    # 2 座也要能开（下限），别把 min/max 写死成 3
    s2 = live_session.create_session(
        game_slug=GAME,
        seats=["showhand_random", "showhand_tight"],
        owner_id=OWNER,
    )
    assert len(s2["seats"]) == 2, s2["seats"]
    live_session.finish_session(s2["session_id"])
    print("  live: 3 座与 2 座都能开房并正常收场")


def test_replay_private() -> None:
    """回放必须带 private：牌类复盘要看底牌（runner 通道 / live 通道都要有）。"""
    seats = [{"type": "baseline", "id": "showhand_tight"} for _ in range(3)]
    r = agent_match.create_match(seats=seats, game_slug=GAME, seed=88,
                                 affect_ladder=False, owner_id=OWNER)
    path = os.path.join(agent_match.MATCH_DIR, f"{r['match_id']}.json")
    with open(path, encoding="utf-8") as fh:
        replay = json.load(fh)
    turn0 = replay["turns"][0]
    assert all("private" in o for o in turn0["obs"]), "对局回放缺 private 帧"
    assert all(o["private"].get("hole") for o in turn0["obs"]), turn0["obs"]
    final = replay.get("final") or {}
    assert final and all("private" in o for o in final["obs"]), "终局帧缺 private"
    v = final["obs"][0]["visible"]
    assert v["street"] == 4, f"终局帧不是摊牌：street={v['street']}"
    shown = [len(p["cards"]) for p in v["players"] if not p["folded"]]
    assert shown and all(n == 5 for n in shown), f"摊牌没亮满 5 张：{shown}"
    print(f"  replay: turns/final 都带 private，摊牌帧亮牌 {shown}")


def test_sandbox_served() -> None:
    from fastapi.testclient import TestClient
    from control_plane.main import app

    with TestClient(app) as c:
        r = c.get(f"/api/games/{GAME}")
        assert r.status_code == 200, r.status_code
        fe = (r.json().get("game") or {}).get("frontend") or {}
        sb = fe.get("sandbox") or {}
        assert sb.get("url") and sb.get("contract") == "arena.sandbox@1", sb
        r2 = c.get(sb["url"])
        assert r2.status_code == 200, (sb["url"], r2.status_code)
        body = r2.text
        assert "export const adapt" in body and "arena.sandbox@1" in body, "沙盘缺 adapt 或契约"
        assert "stud" in body, "沙盘没写本游戏的 extra 键"
    print("  sandbox: 下发 200、契约 arena.sandbox@1、adapt 在")


def main() -> None:
    print("showhand 自检")
    test_manifest()
    test_kernel_rules()
    test_eval()
    test_match_2p_and_3p()
    test_bots_legal()
    test_showdown_frame()
    test_live_three_seats()
    test_replay_private()
    test_sandbox_served()
    print("ALL GREEN")


if __name__ == "__main__":
    main()
