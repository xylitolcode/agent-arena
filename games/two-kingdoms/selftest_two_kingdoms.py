"""双王共治内核自检：seed 复现、朝会阶段推进、投票/僵持/弃牌代价、出牌与还债、
逾期与结局优先级、非法动作兜底、三档 bot 能收口。

    control-plane/.venv/Scripts/python.exe games/two-kingdoms/selftest_two_kingdoms.py
"""
from __future__ import annotations

import json
import random
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import content as C  # noqa: E402
from bots import BOTS  # noqa: E402
from engine import (  # noqa: E402
    Edict, HandCard, KingdomsState, Slot, TwoKingdoms,
)

CONFIG = {"max_courts": 40}


def _state(**over) -> KingdomsState:
    """带默认值的手搓状态：方便直接摆到某个阶段。"""
    k = TwoKingdoms()
    base = replace(k.init(7, CONFIG, 2), tick=10, phase="play", to_act=0,
                   plays_left=(2, 2), finished=(False, False))
    return replace(base, **over)


def _tracks(state: KingdomsState) -> dict:
    return {name: state.tracks[i] for i, name in enumerate(C.TRACKS)}


def test_init() -> None:
    k = TwoKingdoms()
    a = k.init(42, CONFIG, 2)
    b = k.init(42, CONFIG, 2)
    c = k.init(43, CONFIG, 2)
    assert k.hash(a) == k.hash(b), "同 seed 开局必须一致"
    assert k.hash(a) != k.hash(c), "不同 seed 开局应不同"
    assert len(a.edict_order) == 12 and a.edict_order[0] == "R00"
    assert len(set(a.edict_order)) == 12 and set(a.edict_order) <= set(C.EDICTS)
    assert [len(d) for d in a.decks] == [24, 24]
    assert {x: a.decks[0].count(x) for x in C.INNER_DECK} == C.INNER_DECK
    assert {x: a.decks[1].count(x) for x in C.OUTER_DECK} == C.OUTER_DECK
    assert a.tracks == (5, 5, 5, 5, 2) and a.debt == 20
    assert a.chars == (("hermann",), ("glenn",))
    for seat in (0, 1):
        assert k.observe(a, seat)["legal_actions"] == ["STAY"]
    try:
        k.init(1, CONFIG, 3)
        raise AssertionError("3 座应当被拒")
    except ValueError:
        pass
    print("  ok   init 确定性 / 12 王命(R00 先出) / 牌堆 24+24 / 3 座被拒")


def test_observe_shape() -> None:
    k = TwoKingdoms()
    s = k.init(7, CONFIG, 2)
    for seat in (0, 1):
        obs = k.observe(s, seat)
        assert obs["tick"] == 0 and obs["you"]["seat"] == seat
        assert obs["you"]["side"] == ("inner" if seat == 0 else "outer")
        vis = obs["visible"]
        for key in ("court", "max_courts", "phase", "to_act", "tracks", "debt", "hands",
                    "chars", "table", "event", "flags", "events", "over", "outcome", "ending"):
            assert key in vis, key
        assert all(isinstance(x, str) for x in obs["legal_actions"])
        assert obs["legal_actions"], "legal_actions 不能为空"
    print("  ok   observe 形状 / 起手 legal_actions=[STAY]")


def test_first_court_flow() -> None:
    k = TwoKingdoms()
    s = k.init(1, CONFIG, 2)
    s1 = k.step(s, [{"action": "STAY"}, {"action": "STAY"}])
    assert s1.court == 1 and s1.tick == 1
    assert len(s1.table) == 1 and s1.table[0].eid == "R00" and s1.table[0].due == 4
    assert [len(h) for h in s1.hands] == [1, 1], "第一朝会各抽 1 张"
    assert s1.phase in ("vote", "play")
    if s1.phase == "vote":
        l0 = k.observe(s1, 0)["legal_actions"]
        l1 = k.observe(s1, 1)["legal_actions"]
        assert l0 and all(a.startswith("VOTE:") for a in l0), l0
        assert l1 and all(a.startswith("VOTE:") for a in l1), l1
        common = [a for a in l0 if a in l1]
        assert common, "至少要有一个两座都能投的选项"
        s2 = k.step(s1, [{"action": common[0]}, {"action": common[0]}])
    else:
        s2 = s1
    assert s2.phase == "play"
    l0 = k.observe(s2, 0)["legal_actions"]
    l1 = k.observe(s2, 1)["legal_actions"]
    assert l0 != ["STAY"] and l1 == ["STAY"], (l0, l1)
    assert "END" in l0
    # 座位上谁先：座位 0
    assert k.observe(s2, 0)["visible"]["to_act"] == 0
    print("  ok   第 1 朝会：抽牌 / 翻 R00(期限 4) / 投票→座位 0 先出牌")


def test_vote_rules() -> None:
    k = TwoKingdoms()
    base = _state(phase="vote", to_act=-1, event="E04", votes=("", ""), table=(),
                  hands=((), ()), plays_left=(0, 0))
    l0 = k.observe(base, 0)["legal_actions"]
    l1 = k.observe(base, 1)["legal_actions"]
    assert l0 == ["VOTE:a", "VOTE:b", "VOTE:c"], l0
    assert l1 == ["VOTE:a", "VOTE:b"], "E04 的 c 是 [内] 专属，1 号不能投"

    # 两票相同 → 执行（E04 a：民心-1 王意-1）
    s1 = k.step(base, [{"action": "VOTE:a"}, {"action": "VOTE:a"}])
    assert s1.phase == "play" and not s1.vote_gap
    assert _tracks(s1) == {"民心": 4, "军心": 5, "国库": 5, "圣眷": 5, "王意": 1}, _tracks(s1)

    # 两票不同 → 僵持：无效果，王意 +1
    s2 = k.step(base, [{"action": "VOTE:b"}, {"action": "VOTE:a"}])
    assert s2.vote_gap and s2.phase == "play"
    assert _tracks(s2) == {"民心": 5, "军心": 5, "国库": 5, "圣眷": 5, "王意": 3}, _tracks(s2)
    assert "僵持" in "".join(s2.log)

    # [内] 专属选项：1 号越权投 c 被兜底成 a；0 号投 c 即单独拍板执行（不僵持）
    s3 = k.step(base, [{"action": "VOTE:c"}, {"action": "VOTE:c"}])
    assert s3.votes == ("c", "a") and not s3.vote_gap
    assert "密诏残页·壹" in s3.flags
    assert _tracks(s3) == {"民心": 7, "军心": 5, "国库": 5, "圣眷": 5, "王意": 4}, _tracks(s3)
    assert "专属拍板" in "".join(s3.log)
    print("  ok   投票：一致执行 / 不同僵持(王意+1, 无效果) / [内]专属越权兜底 + 专属拍板")


def test_vote_cost_and_soft() -> None:
    k = TwoKingdoms()
    # E03 c 是 [外] 专属且要弃 1 张密探
    base = _state(phase="vote", to_act=-1, event="E03", votes=("", ""), table=())
    no_card = replace(base, hands=((HandCard("c1", "金币"),), (HandCard("c2", "兵员"),)))
    assert "VOTE:c" not in k.observe(no_card, 1)["legal_actions"], "没密探就不许选 c"
    with_card = replace(base, hands=((HandCard("c1", "金币"),), (HandCard("c2", "密探"),)))
    assert "VOTE:c" in k.observe(with_card, 1)["legal_actions"]
    s = k.step(with_card, [{"action": "VOTE:c"}, {"action": "VOTE:c"}])
    assert "密探" in s.discards[1] and all(c.label != "密探" for c in s.hands[1])
    assert "mago" in s.chars[0], "E03 B/C 给内务人物牌草药师玛歌"
    assert _tracks(s) == {"民心": 6, "军心": 5, "国库": 5, "圣眷": 5, "王意": 2}, _tracks(s)

    # E05b c 是软代价：没「人情」也能投，执行时改判军心-2
    e05b = _state(phase="vote", to_act=-1, event="E05b", votes=("", ""), table=())
    poor = replace(e05b, hands=((HandCard("c1", "金币"),), ()))
    assert "VOTE:c" in k.observe(poor, 0)["legal_actions"]
    s2 = k.step(poor, [{"action": "VOTE:c"}, {"action": "VOTE:c"}])
    assert _tracks(s2)["军心"] == 3, _tracks(s2)
    rich = replace(e05b, hands=((HandCard("c1", "人情"),), ()))
    s3 = k.step(rich, [{"action": "VOTE:c"}, {"action": "VOTE:c"}])
    assert _tracks(s3)["军心"] == 6, _tracks(s3)
    assert "人情" in s3.discards[0] and not s3.hands[0]
    print("  ok   投票代价：弃密探 / 没牌不许选 / 软代价弃不出改判军心-2")


def test_play_rules() -> None:
    k = TwoKingdoms()
    ed = Edict("R00", due=4, slots=(Slot("inner", "金币"), Slot("outer", "兵员")))
    base = _state(
        phase="play", to_act=0, table=(ed,), debt=4,
        hands=((HandCard("c1", "金币"), HandCard("c2", "粮草")),
               (HandCard("c3", "兵员"), HandCard("c4", "密探"))),
        plays_left=(2, 2), finished=(False, False),
    )
    l0 = k.observe(base, 0)["legal_actions"]
    assert "PLAY:c1:R00" in l0 and "FOLD:c1,c2:R00" in l0
    assert "CHAR:hermann:R00" not in l0, "R00 内务侧只有 1 个槽，人物牌要 2 空槽才能打"
    assert "PAY:c1" in l0 and "END" in l0
    assert "PLAY:c2:R00" not in l0, "标签不匹配不能对牌"

    # 对牌：填 1 槽，扣 1 次出牌，仍轮到座位 0
    s1 = k.step(base, [{"action": "PLAY:c1:R00"}, {"action": "STAY"}])
    assert s1.table[0].slots[0].filled and not s1.table[0].slots[1].filled
    assert s1.plays_left == (1, 2) and s1.to_act == 0 and s1.phase == "play"
    assert "金币" in s1.discards[0] and all(c.uid != "c1" for c in s1.hands[0])
    # 内务侧已满：没有可用出牌，只剩 END
    assert k.observe(s1, 0)["legal_actions"] == ["END"], k.observe(s1, 0)["legal_actions"]
    s2 = k.step(s1, [{"action": "END"}, {"action": "STAY"}])
    assert s2.to_act == 1 and s2.phase == "play"
    # 1 号：对牌喂满 → 奖励王意-1，王命离桌
    l1 = k.observe(s2, 1)["legal_actions"]
    assert "PLAY:c3:R00" in l1 and "CHAR:glenn:R00" not in l1, "外务侧只剩 1 空槽，不能打人物牌"
    s3 = k.step(s2, [{"action": "STAY"}, {"action": "PLAY:c3:R00"}])
    assert s3.table == () and _tracks(s3)["王意"] == 1, _tracks(s3)
    assert s3.plays_left == (1, 1)
    s4 = k.step(s3, [{"action": "STAY"}, {"action": "END"}])
    assert s4.phase == "resolve"

    # 还债：PAY 不占出牌次数；债清当刻圣眷 +1（一次性）
    debt_state = _state(phase="play", to_act=0, table=(), debt=2,
                        hands=((HandCard("c1", "金币"), HandCard("c2", "金币")), ()),
                        plays_left=(2, 2), finished=(False, False))
    assert "PAY:c1" in k.observe(debt_state, 0)["legal_actions"]
    p1 = k.step(debt_state, [{"action": "PAY:c1"}, {"action": "STAY"}])
    assert p1.debt == 0 and p1.plays_left == (2, 2) and p1.to_act == 0
    assert _tracks(p1)["圣眷"] == 6 and p1.debt_bonus_given
    assert "PAY:c2" not in k.observe(p1, 0)["legal_actions"], "债清了就不能再 PAY"

    # 人物牌：一次顶同侧 2 空槽
    big = Edict("R02", due=6, slots=(Slot("outer", "兵员"), Slot("outer", "兵员"),
                                      Slot("outer", "军粮"), Slot("inner", "粮草")))
    cs = _state(phase="play", to_act=1, table=(big,), plays_left=(2, 2),
                finished=(True, False), hands=((), ()), chars=((), ("glenn",)))
    assert "CHAR:glenn:R02" in k.observe(cs, 1)["legal_actions"]
    cs2 = k.step(cs, [{"action": "STAY"}, {"action": "CHAR:glenn:R02"}])
    assert cs2.chars[1] == ()
    assert sum(1 for s in cs2.table[0].slots if s.side == "outer" and s.filled) == 2
    assert cs2.plays_left == (2, 1)
    print("  ok   出牌：对牌/人物牌顶 2 槽/喂饱奖励/还债不占次数/债清圣眷+1")


def test_overdue_and_endings() -> None:
    k = TwoKingdoms()
    # 逾期：到期结算仍未喂饱 → 绞架与乌鸦
    ed = Edict("R00", due=5, slots=(Slot("inner", "金币"), Slot("outer", "兵员")))
    s = _state(phase="resolve", to_act=-1, court=5, table=(ed,))
    s2 = k.step(s, [{"action": "STAY"}, {"action": "STAY"}])
    assert k.is_terminal(s2) and s2.ending == "gallows"
    res = k.result(s2)
    assert res["outcome"] == "loss" and res["scores"][0] == res["scores"][1]

    def judge(tracks=None, *, court=10, debt=0, flags=()):
        st = _state(phase="resolve", to_act=-1, court=court, debt=debt,
                    flags=frozenset(flags),
                    tracks=tuple(tracks or (5, 5, 5, 5, 2)))
        return k._judge(st)

    assert judge((5, 5, 5, 5, 9)) == "gallows"
    assert judge((1, 5, 5, 5, 2)) == "people_bell"
    assert judge((5, 1, 5, 5, 2)) == "swords_council"
    assert judge((5, 9, 5, 5, 6)) == "swords_council"
    assert judge((5, 5, 1, 5, 2)) == "empty_treasury"
    assert judge((5, 5, 5, 1, 2)) == "white_crown"
    assert judge((5, 5, 5, 9, 2)) == "white_crown"
    assert judge((5, 5, 3, 5, 8), flags=C.MONEY_FLAGS) == "raven"
    assert judge((5, 5, 3, 5, 8)) == ""
    # 终局（第 40 朝会）
    pages = C.PAGES_FLAGS
    assert judge((7, 7, 5, 5, 6), court=40, flags=pages) == "pendulum_stop"
    assert judge((7, 7, 5, 5, 5), court=40) == "dual_regency"
    assert judge((6, 6, 5, 5, 4), court=40) == "loyal_end"
    assert judge((5, 5, 5, 5, 4), court=40, debt=3) == "white_crown"
    assert judge((5, 5, 5, 5, 4), court=40, debt=0) == "loyal_end"
    # 即时结局：走一次 resolve 真落到终局
    st = _state(phase="resolve", to_act=-1, court=12, table=(),
                tracks=(5, 5, 3, 5, 8), flags=frozenset(C.MONEY_FLAGS))
    st2 = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
    assert st2.ending == "raven" and k.result(st2)["outcome"] == "win"
    print("  ok   逾期→绞架 / 五轨阈值 / 渡鸦号优先于绞架 / 终局 3 结局 + 圣白之冠")


def test_event_scheduling() -> None:
    k = TwoKingdoms()
    # 定时事件：第 6 朝会 E05，第 8 朝会 E01，第 10 朝会 E02，第 39 朝会 E36
    for court, eid in ((6, "E05"), (8, "E01"), (10, "E02"), (12, "E03"),
                       (15, "E07"), (30, "E02"), (39, "E36")):
        st = _state(phase="start", to_act=-1, court=court, table=(), event="", event_auto=False,
                    votes=("", ""), plays_left=(0, 0), finished=(False, False),
                    tracks=(5, 5, 5, 5, 5),
                    decks=state_decks())
        out = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
        assert out.event == eid, (court, eid, out.event)
        assert out.phase == "vote"
    # 同朝会多条（第 20 朝会 E02 催收人 + E08 疯王的梦）：按编号排队，只结算队首，其余顺延
    st = _state(phase="start", to_act=-1, court=20, table=(), event="", event_auto=False,
                votes=("", ""), plays_left=(0, 0), finished=(False, False),
                tracks=(5, 5, 5, 5, 5), decks=state_decks())
    out = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
    assert out.event == "E02" and out.event_queue == ("E08",), (out.event, out.event_queue)
    # 只到 E08 这一天（E02 已提前触发过）：王意≥5 才入列
    st = _state(phase="start", to_act=-1, court=20, table=(), event="", event_auto=False,
                votes=("", ""), plays_left=(0, 0), finished=(False, False),
                tracks=(5, 5, 5, 5, 5), timed_done=frozenset({"E02@20"}), decks=state_decks())
    out = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
    assert out.event == "E08"
    # E08 条件不满足（王意 4<5）：跳过，不入队
    st = _state(phase="start", to_act=-1, court=20, table=(), event="", event_auto=False,
                votes=("", ""), plays_left=(0, 0), finished=(False, False),
                tracks=(5, 5, 5, 5, 4), timed_done=frozenset({"E02@20"}), decks=state_decks())
    out = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
    assert out.event != "E08", "王意<5 时 E08 应跳过"
    # 连锁事件：flag 到点触发；E11b 无选项自动结算
    st = _state(phase="start", to_act=-1, court=14, table=(), event="", event_auto=False,
                votes=("", ""), plays_left=(0, 0), finished=(False, False),
                flags=frozenset({"瘟疫潜伏"}), decks=state_decks())
    out = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
    assert out.event == "E01b" and out.phase == "vote"
    st = _state(phase="start", to_act=-1, court=25, table=(), event="", event_auto=False,
                votes=("", ""), plays_left=(0, 0), finished=(False, False),
                flags=frozenset({"炼金"}), decks=state_decks())
    out = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
    assert out.event == "E11b" and out.event_auto and out.votes == ("auto", "auto")
    assert out.phase == "play" and out.to_act == 0
    assert any("炼金判定" in line for line in out.log), out.log
    # 队列里剩的历史事件优先于当天新事件
    st = _state(phase="start", to_act=-1, court=7, table=(), event="", event_auto=False,
                votes=("", ""), plays_left=(0, 0), finished=(False, False),
                event_queue=("E04",), decks=state_decks())
    out = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
    assert out.event == "E04" and out.event_queue == ()
    # 池事件池子完整性：29 条池事件
    assert len(C.POOL_IDS) == 29 and len(C.TIMED_IDS) == 7 and len(C.CHAIN_IDS) == 5
    assert len(C.EVENTS) == 41
    print("  ok   事件调度：定时/条件跳过/连锁/自动结算/队列顺延；41 条事件表完整")


def state_decks():
    """测试用：未动过的两副牌堆。"""
    return TwoKingdoms().init(3, CONFIG, 2).decks


def test_illegal_fallback() -> None:
    k = TwoKingdoms()
    s = k.init(3, CONFIG, 2)
    h0 = k.hash(s)
    s1 = k.step(s, [{"action": "PLAY:zzz:R00"}, None])
    assert k.hash(s1) != h0 and s1.court == 1 and s1.tick == 1
    assert len(s1.table) == 1, "非法动作不该改变桌面"
    s2 = k.step(s1, ["junk", {"action": ""}])
    assert s2.tick == 2
    # 出牌阶段乱写 → 按 END 兜底，不抛异常
    ed = Edict("R00", due=4, slots=(Slot("inner", "金币"), Slot("outer", "兵员")))
    st = _state(phase="play", to_act=0, table=(ed,),
                hands=((HandCard("c1", "金币"),), (HandCard("c2", "兵员"),)),
                plays_left=(2, 2), finished=(False, False))
    st2 = k.step(st, [{"action": "PLAY:c999:R00"}, {"action": "STAY"}])
    assert st2.finished[0] and st2.to_act == 1 and len(st2.hands[0]) == 1
    print("  ok   非法动作兜底：不抛异常 / 不改盘面 / 出牌乱写按 END")


def _play(kernel: TwoKingdoms, config: dict, seed: int, h0: str, h1: str, cap: int = 4000):
    state = kernel.init(seed, config, 2)
    rng = random.Random(seed)
    hashes = [kernel.hash(state)]
    handlers = (BOTS[h0], BOTS[h1])
    steps = 0
    while not kernel.is_terminal(state):
        actions = []
        for seat in (0, 1):
            obs = kernel.observe(state, seat)
            act = handlers[seat](obs, rng)
            assert isinstance(act, dict) and isinstance(act.get("action"), str), (seat, act)
            assert act["action"] in obs["legal_actions"], (seat, act, obs["legal_actions"][:8])
            actions.append(act)
        state = kernel.step(state, actions)
        hashes.append(kernel.hash(state))
        steps += 1
        assert steps <= cap, f"对局没有收口（{steps} 步）"
    return state, hashes


def test_notes() -> None:
    k = TwoKingdoms()

    def drive_to_vote(s: KingdomsState) -> KingdomsState:
        for _ in range(400):
            if s.phase == "vote" or k.is_terminal(s):
                return s
            acts = []
            for seat in (0, 1):
                legal = k.observe(s, seat)["legal_actions"]
                acts.append({"action": "END" if "END" in legal else "STAY"})
            s = k.step(s, acts)
        raise AssertionError("没走到投票阶段")

    # 1) 真开局走到投票：两座各一条、指向不同普通选项、只进 you.note 不进 visible
    seen = 0
    for seed in range(1, 13):
        s = drive_to_vote(k.init(seed, CONFIG, 2))
        if s.phase != "vote":
            continue
        seen += 1
        o0, o1 = k.observe(s, 0), k.observe(s, 1)
        n0, n1 = o0["you"]["note"], o1["you"]["note"]
        assert n0 and n1, (seed, n0, n1)
        assert n0["opt"] != n1["opt"], f"两座密报应指向不同选项（seed {seed}）"
        ev = o0["visible"]["event"]
        assert ev["rumored"] is True
        keys = {o["key"] for o in ev["options"] if not o["side"]}
        assert n0["opt"] in keys and n1["opt"] in keys
        for n in (n0, n1):
            assert n["track"] in ("民心", "军心", "国库") and abs(n["delta"]) in (1, 2), n
            assert n["kind"] in ("risk", "boon") and n["opt_label"] and n["text"]
            assert (n["kind"] == "risk") == (n["delta"] < 0), n
        assert o0["visible"] == o1["visible"], "visible 必须完全一致（明牌部分）"
        blob0 = json.dumps(o0, ensure_ascii=False)
        assert "密报（仅你可见）" not in json.dumps(o0["visible"], ensure_ascii=False)
        assert '"note"' not in json.dumps(o0["visible"], ensure_ascii=False)
        assert n1["text"] not in blob0, "对方密报不能出现在自己的观察里"
        assert (k.observe(s, 0)["you"]["note"] == n0), "同状态同座观察必须可复现"
    assert seen >= 6, f"12 个 seed 里只碰到 {seen} 次投票事件"

    # 2) 应验：执行选项 = 密报所指 + 该座密报叠加；只叠指向被执行项的；投完作废
    base = _state(phase="vote", to_act=-1, event="E04", votes=("", ""), table=(),
                  hands=((), ()), plays_left=(0, 0),
                  notes=(("a", "民心", -1), ("b", "国库", 2)))
    assert k.observe(base, 0)["you"]["note"]["kind"] == "risk"
    assert k.observe(base, 1)["you"]["note"]["kind"] == "boon"
    # E04 a：民心-1 王意-1 → 叠 0 号密报（民心-1）；1 号密报指 b，不应验
    s1 = k.step(base, [{"action": "VOTE:a"}, {"action": "VOTE:a"}])
    assert _tracks(s1) == {"民心": 3, "军心": 5, "国库": 5, "圣眷": 5, "王意": 1}, _tracks(s1)
    assert "密报应验" in "".join(s1.log)
    assert s1.notes == (("", "", 0), ("", "", 0)), "投完票密报作废"
    # 僵持：谁的密报都不应验
    s2 = k.step(base, [{"action": "VOTE:a"}, {"action": "VOTE:b"}])
    assert s2.vote_gap and _tracks(s2)["民心"] == 5 and _tracks(s2)["国库"] == 5
    # 无密报的旧盘面照常：note=None、rumored=False，效果不叠
    plain = replace(base, notes=(("", "", 0), ("", "", 0)))
    assert k.observe(plain, 0)["you"]["note"] is None
    assert k.observe(plain, 0)["visible"]["event"]["rumored"] is False
    s3 = k.step(plain, [{"action": "VOTE:a"}, {"action": "VOTE:a"}])
    assert _tracks(s3) == {"民心": 4, "军心": 5, "国库": 5, "圣眷": 5, "王意": 1}, _tracks(s3)

    # 3) 自动事件（无选项）不产密报
    st = _state(phase="start", event_queue=("E11b",), event="", log=(), history=(),
                notes=(("", "", 0), ("", "", 0)))
    st2 = k.step(st, [{"action": "STAY"}, {"action": "STAY"}])
    assert st2.event == "E11b" and st2.event_auto and st2.notes == (("", "", 0), ("", "", 0))
    assert k.observe(st2, 0)["you"]["note"] is None
    assert k.observe(st2, 0)["visible"]["event"]["rumored"] is False
    print(f"  ok   密报：两座指向不同选项 / 只进 you.note / 应验叠加 / 僵持与自动事件不应验")


def test_replay_and_bots() -> None:
    k = TwoKingdoms()
    s, h1 = _play(k, CONFIG, 11, "tk_steward", "tk_steward")
    _, h2 = _play(k, CONFIG, 11, "tk_steward", "tk_steward")
    assert h1 == h2, "同 seed 同策略必须逐拍一致"
    assert k.is_terminal(s)
    res = k.result(s)
    assert res["outcome"] in ("win", "loss") and res["scores"][0] == res["scores"][1]
    assert res["ending"] in C.ENDINGS

    endings: dict[str, int] = {}
    seeds = range(1, 17)
    for seed in seeds:
        for h0_, h1_ in (("tk_random", "tk_random"), ("tk_steward", "tk_steward"),
                         ("tk_regent", "tk_regent"), ("tk_steward", "tk_regent")):
            st, _ = _play(k, CONFIG, seed, h0_, h1_)
            assert k.is_terminal(st)
            res_ = k.result(st)
            assert res_["ending"] in C.ENDINGS and res_["scores"][0] == res_["scores"][1]
            key = f"{h0_}+{h1_}:{res_['ending']}"
            endings[key] = endings.get(key, 0) + 1

    def wins_of(prefix: str) -> int:
        return sum(v for kk, v in endings.items()
                   if kk.startswith(prefix) and C.ENDINGS[kk.split(":")[1]]["win"])

    n = len(seeds)
    rnd, steady, regent = (wins_of("tk_random+tk_random:"), wins_of("tk_steward+tk_steward:"),
                           wins_of("tk_regent+tk_regent:"))
    assert rnd <= n // 4, f"随机档不该能常赢：{rnd}/{n}"
    assert steady >= n * 2 // 3, f"守成派通关率偏低：{steady}/{n}（{endings}）"
    assert regent >= n * 2 // 3, f"摄政派通关率偏低：{regent}/{n}（{endings}）"
    print(f"  ok   同 seed 逐拍复现 / 4 组 bot × {n} seed 全部收口"
          f"（随机 {rnd}/{n}，守成 {steady}/{n}，摄政 {regent}/{n}）")
    print("       结局分布样例：" + ", ".join(
        f"{kk}×{v}" for kk, v in sorted(endings.items())[:6]))


def main() -> int:
    tests = [
        test_init, test_observe_shape, test_first_court_flow, test_vote_rules,
        test_vote_cost_and_soft, test_play_rules, test_overdue_and_endings,
        test_event_scheduling, test_illegal_fallback, test_notes, test_replay_and_bots,
    ]
    for t in tests:
        t()
    print(f"two-kingdoms selftest: {len(tests)} 组通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())