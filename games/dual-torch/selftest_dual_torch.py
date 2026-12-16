"""双炬内核自检：seed 复现、合击/挡刀/点灯规则、非法动作兜底、合作结算。

    control-plane/.venv/Scripts/python.exe games/dual-torch/selftest_dual_torch.py
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bots import BOTS  # noqa: E402
from engine import (  # noqa: E402
    Beacon, DualTorch, DualTorchState, Hero, Monster,
)

CONFIG = {"size": 7, "max_ticks": 36, "beacons": 3, "rocks": 4}


def _base_state(**over) -> DualTorchState:
    """空棋盘测试态：无石头、无怪、无灯，方便用手摆局面。"""
    base = dict(
        seed=1, size=5, tick=0, max_ticks=10, hero_hp=5,
        rocks=(), heroes=(Hero(0, 0, 4, 5), Hero(1, 4, 4, 5)),
        beacons=(Beacon("b1", 2, 0),), monsters=(),
        kills=0, next_mid=1, next_spawn=99, extra_spawns=0, events=(),
    )
    base.update(over)
    return DualTorchState(**base)


def test_init() -> None:
    k = DualTorch()
    a = k.init(42, CONFIG, 2)
    b = k.init(42, CONFIG, 2)
    c = k.init(43, CONFIG, 2)
    assert k.hash(a) == k.hash(b), "同 seed 开局必须一致"
    assert k.hash(a) != k.hash(c), "不同 seed 开局应不同"
    assert len(a.beacons) == 3 and len(a.rocks) == 4
    reserved = {(h.x, h.y) for h in a.heroes} | {(b.x, b.y) for b in a.beacons}
    assert not (set(a.rocks) & reserved), "石头不能压在出生点或灯塔上"
    assert len({(h.x, h.y) for h in a.heroes}) == 2
    # 非法座位数直接拒
    try:
        k.init(1, CONFIG, 3)
        raise AssertionError("3 座应当被拒")
    except ValueError:
        pass
    print("  ok   init 确定性 / 布局不重叠 / 座位数校验")


def test_observe_shape() -> None:
    k = DualTorch()
    s = k.init(7, CONFIG, 2)
    for seat in (0, 1):
        obs = k.observe(s, seat)
        assert obs["tick"] == 0
        assert set(obs["you"]) == {"seat", "pos", "hp", "alive"}
        vis = obs["visible"]
        for key in ("size", "heroes", "beacons", "monsters", "rocks", "events", "over", "outcome"):
            assert key in vis, key
        legal = obs["legal_actions"]
        assert legal and "GUARD" in legal and "WAIT" in legal
        assert len(legal) <= 12, f"合法动作太多：{legal}"
        assert all(isinstance(x, str) for x in legal)
    print("  ok   observe 形状 / legal_actions 非空且 ≤12")


def test_combo_and_solo() -> None:
    k = DualTorch()
    # 两只英雄都贴 m1（影仆 hp2）
    s = _base_state(
        heroes=(Hero(0, 1, 1, 5), Hero(1, 3, 1, 5)),
        monsters=(Monster("m1", 2, 1, 2, "shard"),),
    )
    a0 = k.observe(s, 0)
    a1 = k.observe(s, 1)
    assert "ATTACK:m1" in a0["legal_actions"] and "ATTACK:m1" in a1["legal_actions"]
    s2 = k.step(s, [{"action": "ATTACK:m1"}, {"action": "ATTACK:m1"}])
    assert len(s2.monsters) == 0 and s2.kills == 1, s2.monsters
    assert any("合击" in e for e in s2.events), s2.events

    # 单人一击只有 1 伤：同一只影仆还剩 1 血
    s1 = k.step(s, [{"action": "ATTACK:m1"}, {"action": "WAIT"}])
    assert len(s1.monsters) == 1 and s1.monsters[0].hp == 1, s1.monsters
    assert not any("合击" in e for e in s1.events)
    print("  ok   合击 4 伤秒影仆 / 单人 1 伤")


def test_guard() -> None:
    k = DualTorch()
    # hero1 贴 m1，hero0 站在 hero1 旁边并 GUARD
    s = _base_state(
        heroes=(Hero(0, 1, 2, 5), Hero(1, 2, 2, 5)),
        monsters=(Monster("m1", 2, 1, 2, "shard"),),
    )
    s2 = k.step(s, [{"action": "GUARD"}, {"action": "WAIT"}])
    assert s2.heroes[0].hp == 4 and s2.heroes[1].hp == 5, s2.heroes
    assert any("挡下" in e for e in s2.events), s2.events

    # 不相邻的 GUARD 挡不到：hero1 自己挨咬
    s = _base_state(
        heroes=(Hero(0, 0, 4, 5), Hero(1, 2, 2, 5)),
        monsters=(Monster("m1", 2, 1, 2, "shard"),),
    )
    s3 = k.step(s, [{"action": "GUARD"}, {"action": "WAIT"}])
    assert s3.heroes[0].hp == 5 and s3.heroes[1].hp == 4, s3.heroes
    print("  ok   GUARD 相邻挡刀 / 不相邻挡不到")


def test_light_spawn_win() -> None:
    k = DualTorch()
    # hero0 站在 b1 上：LIGHT 合法；点灯会惊动一只影仆
    s = _base_state(heroes=(Hero(0, 2, 0, 5), Hero(1, 4, 4, 5)))
    assert "LIGHT" in k.observe(s, 0)["legal_actions"]
    s2 = k.step(s, [{"action": "LIGHT"}, {"action": "WAIT"}])
    assert s2.beacons[0].lit and s2.extra_spawns == 0
    assert any("点亮灯塔" in e for e in s2.events), s2.events
    # 点灯的动静同一 tick 的影兽阶段就兑现：立刻多刷一只影仆
    assert len(s2.monsters) == 1, s2.monsters
    assert any("涌出" in e for e in s2.events), s2.events
    s3 = k.step(s2, [{"action": "WAIT"}, {"action": "WAIT"}])
    assert len(s3.monsters) == 1, "没有额外惊动时不该凭空多怪"

    # 三灯全亮 = 立刻终局 win，两座同分且含通关 +15
    beacons = (Beacon("b1", 1, 0, True), Beacon("b2", 3, 0, True), Beacon("b3", 2, 2, False))
    s = _base_state(
        beacons=beacons, heroes=(Hero(0, 2, 2, 5), Hero(1, 4, 4, 5)),
    )
    s4 = k.step(s, [{"action": "LIGHT"}, {"action": "WAIT"}])
    assert k.is_terminal(s4)
    res = k.result(s4)
    assert res["outcome"] == "win" and res["scores"][0] == res["scores"][1], res
    assert res["scores"][0] == 3 * 100 + 10 * 10 + 15, res
    assert k.observe(s4, 1)["visible"]["outcome"] == "win"
    print("  ok   点灯惊怪 / 三灯终局 win / 同分结算")


def test_loss_terminal() -> None:
    k = DualTorch()
    # 回合耗尽 = loss
    s = _base_state(tick=9, max_ticks=10)
    s2 = k.step(s, [{"action": "WAIT"}, {"action": "WAIT"}])
    assert k.is_terminal(s2) and k.result(s2)["outcome"] == "loss", k.result(s2)

    # 两人都倒 = loss，倒下后 legal 只剩 STAY
    s = _base_state(
        heroes=(Hero(0, 1, 1, 1), Hero(1, 3, 1, 1)),
        monsters=(Monster("m1", 2, 1, 2, "shard"), Monster("m2", 4, 1, 2, "shard")),
    )
    s3 = k.step(s, [{"action": "WAIT"}, {"action": "WAIT"}])
    assert not any(h.alive for h in s3.heroes) and k.is_terminal(s3)
    assert k.result(s3)["outcome"] == "loss"
    assert k.observe(s3, 0)["legal_actions"] == ["STAY"]
    print("  ok   回合耗尽 loss / 双倒终局 / 倒下只剩 STAY")


def test_illegal_fallback() -> None:
    k = DualTorch()
    s = k.init(3, CONFIG, 2)
    h0 = k.hash(s)
    # 越界 / 不存在的怪 / 胡写：都当原地不动，不抛异常、不改盘面
    s2 = k.step(s, [{"action": "ATTACK:m99"}, {"action": "MOVE:Q"}])
    assert k.hash(s2) != h0  # tick 前进了
    assert s2.heroes == s.heroes, "非法动作不该改变站位"
    s3 = k.step(s, [{"action": "TELEPORT"}, {"action": ""}, "junk"])
    assert s3.heroes == s.heroes
    # 两人同一 tick 想挤进同一格：都没动
    s = _base_state(heroes=(Hero(0, 1, 2, 5), Hero(1, 3, 2, 5)))
    s4 = k.step(s, [{"action": "MOVE:E"}, {"action": "MOVE:W"}])
    assert s4.heroes[0].x == 1 and s4.heroes[1].x == 3, s4.heroes
    print("  ok   非法动作兜底 / 抢同一格都不动")


def _play(kernel: DualTorch, config: dict, seed: int, h0: str, h1: str):
    state = kernel.init(seed, config, 2)
    rng = random.Random(seed)
    hashes = [kernel.hash(state)]
    handlers = (BOTS[h0], BOTS[h1])
    while not kernel.is_terminal(state):
        actions = []
        for seat in (0, 1):
            obs = kernel.observe(state, seat)
            act = handlers[seat](obs, rng)
            assert act["action"] in obs["legal_actions"], (seat, act, obs["legal_actions"])
            actions.append(act)
        state = kernel.step(state, actions)
        hashes.append(kernel.hash(state))
        assert len(hashes) <= state.max_ticks + 2
    return state, hashes


def test_replay_and_bots() -> None:
    k = DualTorch()
    state, h1 = _play(k, CONFIG, 11, "dt_guardian", "dt_tactician")
    _, h2 = _play(k, CONFIG, 11, "dt_guardian", "dt_tactician")
    assert h1 == h2, "同 seed 同策略必须逐拍一致"
    res = k.result(state)
    assert k.is_terminal(state) and res["outcome"] in ("win", "loss")
    assert res["scores"][0] == res["scores"][1]
    # 三个档位都能在多个 seed 上把局走完，随机档不崩
    for seed in (1, 2, 3):
        for h0, h1_ in (("dt_random", "dt_random"), ("dt_guardian", "dt_guardian"),
                        ("dt_tactician", "dt_tactician")):
            st, _ = _play(k, CONFIG, seed, h0, h1_)
            assert k.is_terminal(st)
    print("  ok   同 seed 逐拍复现 / 三档 bot 多条 seed 都能收口")


def main() -> int:
    tests = [
        test_init, test_observe_shape, test_combo_and_solo, test_guard,
        test_light_spawn_win, test_loss_terminal, test_illegal_fallback,
        test_replay_and_bots,
    ]
    for t in tests:
        t()
    print(f"dual-torch selftest: {len(tests)} 组通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())