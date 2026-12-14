"""裂谷推塔内核自检：seed 复现、非法动作兜底、组队结算、塔/基地规则。

    python games/lane-clash/selftest_lane_clash.py
"""
from __future__ import annotations

import random
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bots import BOTS  # noqa: E402
from engine import Hero, LaneClash, LaneState, Structure  # noqa: E402

CONFIG = {"length": 21, "max_ticks": 40, "teams": ["0", "0", "1", "1"]}


def _run(kernel: LaneClash, config: dict, ticks: int, seed: int = 7):
    state = kernel.init(seed, config, 4)
    rng = random.Random(seed)
    hashes = [kernel.hash(state)]
    for _ in range(ticks):
        if kernel.is_terminal(state):
            break
        actions = []
        for seat in range(4):
            obs = kernel.observe(state, seat)
            handler = BOTS["lane_captain"] if seat % 2 == 0 else BOTS["lane_pusher"]
            actions.append(handler(obs, rng))
        state = kernel.step(state, actions)
        hashes.append(kernel.hash(state))
    return state, hashes


def test_init() -> None:
    kernel = LaneClash()
    state = kernel.init(1, CONFIG, 4)
    assert [h.team for h in state.heroes] == [0, 0, 1, 1], state.heroes
    assert [h.pos for h in state.heroes] == [2, 3, 18, 17], [h.pos for h in state.heroes]
    structs = {(s.team, s.kind): s.pos for s in state.structures}
    assert structs[(0, "base")] == 0 and structs[(1, "base")] == 20, structs
    assert structs[(0, "tower")] == 7 and structs[(1, "tower")] == 13, structs
    assert all(h.hp == 100 for h in state.heroes)
    print("  init: 4 座 2v2、出生点与建筑位置正确")


def test_determinism() -> None:
    kernel = LaneClash()
    a, ha = _run(kernel, CONFIG, 40)
    b, hb = _run(kernel, CONFIG, 40)
    assert ha == hb, "同 seed 同动作序列的 hash 序列不一致"
    assert a == b
    print(f"  determinism: {len(ha)} 个 tick 的 hash 完全一致")


def test_illegal_action() -> None:
    kernel = LaneClash()
    state = kernel.init(1, CONFIG, 4)
    nxt = kernel.step(state, [{"action": "FLY"}] * 4)
    assert nxt.tick == 1
    assert nxt.heroes == state.heroes, "非法动作应兜成 STAY，不该改变局面"
    print("  illegal: 未知动作兜底为 STAY，不抛异常")


def test_hash_covers_hp() -> None:
    kernel = LaneClash()
    state = kernel.init(1, CONFIG, 4)
    hurt = replace(state, heroes=(replace(state.heroes[0], hp=60),) + state.heroes[1:])
    assert kernel.hash(state) != kernel.hash(hurt)
    print("  hash: 血量变化会改变指纹")


def test_team_friendly_fire() -> None:
    kernel = LaneClash()
    state = kernel.init(1, CONFIG, 4)
    # 把两个蓝队英雄摆到相邻，0 号攻击，队友不该掉血
    heroes = list(state.heroes)
    heroes[0] = replace(heroes[0], pos=5)
    heroes[1] = replace(heroes[1], pos=6)
    state = replace(state, heroes=tuple(heroes))
    obs = kernel.observe(state, 0)
    assert "ATTACK" not in obs["legal_actions"], "没有敌人时不该给 ATTACK"
    nxt = kernel.step(state, [{"action": "ATTACK"}] * 4)
    assert nxt.heroes[1].hp == 100, "同队不该互相掉血"
    print("  teams: 同队不互伤，无目标时 ATTACK 不进合法动作")


def test_base_invulnerable() -> None:
    kernel = LaneClash()
    state = kernel.init(1, CONFIG, 4)
    # 红队塔还活着，蓝队英雄贴着红队基地；红方英雄拉远，避免它被当目标
    heroes = list(state.heroes)
    heroes[0] = replace(heroes[0], pos=19)
    heroes[2] = replace(heroes[2], pos=11)
    heroes[3] = replace(heroes[3], pos=12)
    state = replace(state, heroes=tuple(heroes))
    base_before = next(s.hp for s in state.structures if s.team == 1 and s.kind == "base")
    nxt = kernel.step(state, [{"action": "ATTACK"}] * 4)
    base_after = next(s.hp for s in nxt.structures if s.team == 1 and s.kind == "base")
    assert base_after == base_before, "塔没倒时基地不该掉血"
    assert base_after == 360
    print("  structures: 塔没倒基地无敌")


def test_base_destroyed() -> None:
    kernel = LaneClash()
    state = kernel.init(1, CONFIG, 4)
    # 直接造一个红塔已倒、红基地残血 + 蓝队英雄贴脸的局面
    # 红方英雄拉远，保证贴脸的是基地
    heroes = list(state.heroes)
    heroes[0] = replace(heroes[0], pos=19)
    heroes[2] = replace(heroes[2], pos=11)
    heroes[3] = replace(heroes[3], pos=12)
    structs = [
        replace(s, hp=10) if (s.team == 1 and s.kind == "base") else
        replace(s, hp=0) if (s.team == 1 and s.kind == "tower") else s
        for s in state.structures
    ]
    state = replace(state, heroes=tuple(heroes), structures=tuple(structs))
    assert not kernel.is_terminal(state)
    nxt = kernel.step(state, [{"action": "ATTACK"}] * 4)
    assert kernel.is_terminal(nxt)
    res = kernel.result(nxt)
    assert res["winner_team"] == "0", res
    assert res["outcome"] == "win", res
    print("  result: 拆掉红基地，蓝队（seat0 所在队）获胜")


def test_full_game() -> None:
    kernel = LaneClash()
    state, _ = _run(kernel, {"length": 21, "max_ticks": 80, "teams": ["0", "0", "1", "1"]}, 80)
    assert kernel.is_terminal(state), f"80 tick 还没收口，tick={state.tick}"
    res = kernel.result(state)
    assert res["outcome"] in ("win", "loss", "draw"), res
    assert len(res["scores"]) == 4 and all(s >= 0 for s in res["scores"]), res
    assert res["winner_team"] in (None, "0", "1"), res
    print(f"  game: 80 tick 内收口，winner_team={res['winner_team']}，scores={res['scores']}")


def test_team_config_guard() -> None:
    kernel = LaneClash()
    for bad in ({"length": 21, "max_ticks": 40, "teams": ["0", "1", "1", "1"]},
                {"length": 21, "max_ticks": 40, "teams": ["0", "0", "1"]}):
        try:
            kernel.init(1, bad, 4)
        except ValueError:
            continue
        raise AssertionError(f"非法编成没被拒绝: {bad}")
    print("  teams: 队数/人数不对直接拒绝")


def main() -> None:
    print("lane-clash 内核自检")
    test_init()
    test_determinism()
    test_illegal_action()
    test_hash_covers_hp()
    test_team_friendly_fire()
    test_base_invulnerable()
    test_base_destroyed()
    test_full_game()
    test_team_config_guard()
    print("ALL GREEN")


if __name__ == "__main__":
    main()
