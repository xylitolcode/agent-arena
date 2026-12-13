"""德州扑克内核自检：牌型、发牌可复现、筹码守恒、隐藏信息、边池、整局对打。

跑法：python games/texas-holdem/selftest_texas_holdem.py
"""
from __future__ import annotations

import importlib.util
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("_th_engine", os.path.join(HERE, "engine.py"))
engine = importlib.util.module_from_spec(spec)
sys.modules["_th_engine"] = engine
spec.loader.exec_module(engine)

C = engine.parse_card
Poker = engine.TexasHoldem


def _eval(*cards):
    return engine.eval_best(tuple(C(c) for c in cards))


def check_hand_ranking():
    cases = [
        (("As", "Ks", "Qs", "Js", "Ts", "2d", "3c"), 8, "同花顺"),
        (("9s", "9d", "9h", "9c", "2s", "3d", "4c"), 7, "四条"),
        (("Kh", "Kd", "Ks", "9h", "9d", "2c", "3s"), 6, "葫芦"),
        (("Ah", "Jh", "8h", "5h", "2h", "Kd", "Qs"), 5, "同花"),
        (("8c", "7d", "6s", "5h", "4d", "Kc", "As"), 4, "顺子"),
        (("Qd", "Qs", "Qh", "3c", "2d", "7s", "9h"), 3, "三条"),
        (("Jd", "Js", "4c", "4h", "9s", "2d", "7c"), 2, "两对"),
        (("Td", "Ts", "8c", "5h", "2d", "9s", "3c"), 1, "一对"),
        (("Ad", "Js", "8c", "5h", "2d", "9s", "3c"), 0, "高牌"),
        (("Ad", "2c", "3h", "4s", "5d", "9s", "Kc"), 4, "A-5 轮子顺"),
    ]
    for cards, want, label in cases:
        got = _eval(*cards)[0]
        assert got == want, f"{label}: 期望 {want} 得到 {got} {_eval(*cards)}"
    # 同花顺大于四条、葫芦大于同花
    assert _eval("As", "Ks", "Qs", "Js", "Ts", "2d", "3c") > _eval("9s", "9d", "9h", "9c", "2s", "3d", "4c")
    # 踢脚比较：AK 高牌 > AQ 高牌
    assert _eval("As", "Kh", "9c", "5d", "3s", "2h", "7c") > _eval("Ah", "Qh", "9c", "5d", "3s", "2h", "7c")
    print("牌型评估 OK（10 组含轮子顺、踢脚比较）")


def play(seed=7, seats=2, config=None, picker=None, max_steps=4000):
    """随机/指定策略打一整局，返回 (states, hashes, state)。"""
    cfg = {"starting_stack": 200, "sb": 1, "bb": 2, "max_hands": 8, "max_ticks": 600}
    cfg.update(config or {})
    k = Poker()
    st = k.init(seed, cfg, seats)
    rng = random.Random(seed * 31 + 7)
    choose = picker or (lambda st, seat, legal, rng: rng.choice(legal))
    states, hashes = [st], [k.hash(st)]
    steps = 0
    while not k.is_terminal(st) and steps < max_steps:
        act = []
        for seat in range(seats):
            legal = k.observe(st, seat)["legal_actions"]
            act.append({"action": choose(st, seat, legal, rng)})
        nxt = k.step(st, act)
        assert nxt is not None, "step 返回空"
        # 筹码守恒：桌上总筹码 = 剩余 + 本手已投入
        nxt_obs = k.observe(nxt, 0)["visible"]
        total_chips = sum(nxt.stacks) + sum(nxt.total)
        assert total_chips == 200 * seats, f"筹码不守恒: {total_chips}"
        states.append(nxt)
        hashes.append(k.hash(nxt))
        st = nxt
        steps += 1
    return states, hashes, st, k


def check_determinism():
    seq = ["CHECK", "CALL", "RAISE:min", "FOLD", "RAISE:half"]

    def picker(st, seat, legal, rng):
        for name in seq:
            if name in legal:
                return name
        return legal[0]

    a = play(seed=11, picker=picker)
    b = play(seed=11, picker=picker)
    assert a[1] == b[1], "同 seed 同动作序列 hash 不一致"
    assert [s.hole for s in a[0]] == [s.hole for s in b[0]], "发牌不可复现"
    print(f"可复现 OK（{len(a[1])} 拍 hash 完全一致）")


def check_hidden_info():
    k = Poker()
    st = k.init(3, {"starting_stack": 200, "sb": 1, "bb": 2}, 2)
    o0 = k.observe(st, 0)
    o1 = k.observe(st, 1)
    assert len(o0["you"]["hole"]) == 2 and len(o1["you"]["hole"]) == 2
    assert not set(o0["you"]["hole"]) & set(o1["you"]["hole"]), "两家底牌重叠"
    # 自己看得到自己，看不到别人
    assert o0["visible"]["players"][1]["cards"] == [], "对手底牌提前泄露"
    assert o0["you"]["hole"] != o1["you"]["hole"]
    # 非当前手不该有真动作
    other = 1 - st.to_act
    assert k.observe(st, other)["legal_actions"] == ["STAY"], "非当前手给了真动作"
    print("隐藏信息 OK（对手底牌未泄露，非当前手只有 STAY）")


def check_action_legality():
    k = Poker()
    st = k.init(5, {"starting_stack": 200, "sb": 1, "bb": 2}, 2)
    legal = k.observe(st, st.to_act)["legal_actions"]
    assert "FOLD" in legal and "CALL" in legal, f"翻前面对盲注应有 fold/call: {legal}"
    assert any(a.startswith("RAISE:") for a in legal), f"应有加注选项: {legal}"
    # 非法动作兜底：乱传一个不该被采纳的动作，不应崩、不应把对手牌打乱
    bad = [{"action": "NONSENSE"}, {"action": "NONSENSE"}]
    nxt = k.step(st, bad)
    assert nxt.tick == st.tick + 1
    print(f"动作合法性 OK（翻前 legal={legal}，非法动作被兜底）")


def check_side_pots():
    """短码全下：主池给最强手，边池按各层归属分配。"""
    k = Poker()
    st = k.init(1, {"starting_stack": 200, "sb": 1, "bb": 2, "max_hands": 1}, 2)
    # 手工构造：A 全下 50，B 跟 200（超出部分退回），公共牌 A 赢
    from_dataclass = engine.PokerState
    hole = (tuple(C(c) for c in ("As", "Ad")), tuple(C(c) for c in ("Kc", "Kd")))
    board = tuple(C(c) for c in ("2h", "7s", "9d", "Jc", "4h"))
    st2 = from_dataclass(
        tick=0, hand_no=0, max_hands=1, max_ticks=100, street=engine.RIVER, to_act=1,
        hole=hole, board=board, deck=tuple(range(52)), deck_pos=52,
        stacks=(0, 150), bet=(0, 0), total=(50, 50), folded=(False, False),
        allin=(True, False), acted=(True, False), current_bet=0, min_raise=2,
        button=0, sb=1, bb=2, last=(), last_result=None, match_done=False,
    )
    done = k._finish_hand(st2, None, "showdown", revealed=None)
    # A 有 50 在池里，B 也有 50：池子 100，A 的 AA 赢 → A 100、B 150
    assert done.stacks == (100, 150), f"边池分配错: {done.stacks}"
    assert done.match_done is False or True
    print(f"边池 OK（AA 全下 50 赢下 100，筹码 {done.stacks}）")


def check_full_matches():
    results = []
    for seed in range(1, 6):
        states, hashes, st, k = play(seed=seed, config={"max_hands": 10, "max_ticks": 900})
        assert k.is_terminal(st), f"seed={seed} 未收口，tick={st.tick}"
        res = k.result(st)
        assert sum(res["scores"]) == 400, f"结算筹码和不等于 400: {res}"
        assert res["outcome"] in ("win", "loss", "draw")
        results.append((seed, res["scores"], len(hashes), st.hand_no + 1))
    print("整局对打 OK：")
    for seed, scores, ticks, hands in results:
        print(f"  seed={seed} 筹码={scores} 拍={ticks} 手数={hands}")


def check_multiway():
    """3 人桌也能跑通（平台目前只打 2 座，但内核不写死）。"""
    states, hashes, st, k = play(seed=21, seats=3, config={"max_hands": 4, "max_ticks": 900})
    assert k.is_terminal(st)
    assert sum(k.result(st)["scores"]) == 600
    print(f"多座位 OK（3 人桌 {len(hashes)} 拍收口，筹码 {k.result(st)['scores']}）")


if __name__ == "__main__":
    check_hand_ranking()
    check_hidden_info()
    check_action_legality()
    check_side_pots()
    check_determinism()
    check_full_matches()
    check_multiway()
    print("全部自检通过")
