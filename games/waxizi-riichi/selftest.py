"""真瓦西子日麻自检：发牌不变量、赤 5、透明牌、役种/符点、立直/振听、一炮多响、bot 自对弈。

跑法：python3 selftest.py
"""
from __future__ import annotations

import importlib.util
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name: str, filename: str):
    path = os.path.join(HERE, filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


E = _load("riichi_engine_test", "engine.py")
B = _load("riichi_bots_test", "bots.py")

PASSED = 0


def ok(cond, msg: str) -> None:
    global PASSED
    if not cond:
        raise AssertionError(msg)
    PASSED += 1


def tiles(text: str):
    return tuple(E._parse_action_tiles(text.replace(" ", "")))


def put(state, seat: int, hand):
    hand = tuple(sorted(hand))
    return E.replace(
        state,
        hands=E.WaxiziRiichi._set(state.hands, seat, hand),
        hand_transparent=E.WaxiziRiichi._set(
            state.hand_transparent, seat, tuple(True for _ in hand)),
        hand_red=E.WaxiziRiichi._set(
            state.hand_red, seat, tuple(False for _ in hand)),
    )


def evaluate(hand_text: str, win_text: str, ctx_extra=None):
    hand = tiles(hand_text)
    win = E.parse_tile(win_text)
    st = E.WaxiziRiichi({"rig": False, "joker": False})
    s = st.init(1, {}, 4)
    s = put(s, s.dealer, hand)
    s = E.replace(s, phase=E.PHASE_TURN, to_act=s.dealer, wall_pos=60,
                  last_draw=(s.dealer, win), last_draw_transparent=True,
                  discard_total=4, discard_counts=(1, 1, 1, 1))
    return st._evaluate_win(s, s.dealer, win, True)


# ---------------------------------------------------------------- 1) 发牌
def test_deal():
    eng = E.WaxiziRiichi({"rig": False})
    s = eng.init(123, {}, 4)
    ok(len(s.wall) == 136, "牌墙应为 136 张")
    ok(s.wall_pos == 53, "庄家摸完第 14 张后摸牌位应为 53")
    ok(len(s.hands[s.dealer]) == 14, "庄家 14 张")
    ok(all(len(s.hands[i]) == 13 for i in range(4) if i != s.dealer), "闲家 13 张")
    ok(sum(len(h) for h in s.hands) == 53, "开局共发 53 张")
    ok(len(s.wall[122:]) == 14, "王牌区 14 张")
    ok(len(eng._dora_indicators(s)) == 1, "开局 1 张宝牌指示")
    ok(s.dora_count == 1, "dora_count=1")
    s2 = eng._new_hand(E.replace(s, last_result=(s.hand_no, "ron", (), None)))
    ok(s2.last_result is None, "新盘必须清掉上一盘结算，否则沙盘会挂着旧账签")
    print("PASS 发牌：136/53/王牌 14")


def test_reproducible():
    a = E.WaxiziRiichi({"rig": True})
    b = E.WaxiziRiichi({"rig": True})
    sa = a.init(77, {}, 4)
    sb = b.init(77, {}, 4)
    rng = [random.Random(1), random.Random(2), random.Random(3), random.Random(4)]
    for step in range(200):
        ok(a.hash(sa) == b.hash(sb), f"第 {step} 步 hash 不一致")
        acts = []
        for seat in range(4):
            obs = a.observe(sa, seat)
            acts.append(B.tier1_balanced(obs, rng[seat]))
        sa = a.step(sa, acts)
        sb = b.step(sb, acts)
        if a.is_terminal(sa):
            break
    print("PASS 同 seed 复现：200 步 hash 一致")


# ---------------------------------------------------------------- 2) 牌张守恒
def _physical_counts(state):
    cnt = [0] * E.KIND_COUNT
    glass = [0] * E.KIND_COUNT
    red = 0
    for k, t in zip(state.wall[state.wall_pos:state.wall_tail],
                    state.wall_transparent[state.wall_pos:state.wall_tail]):
        cnt[k] += 1
        glass[k] += bool(t)
    for i in range(4):
        for k, t, r in zip(state.hands[i], state.hand_transparent[i], state.hand_red[i]):
            cnt[k] += 1
            glass[k] += bool(t)
            red += bool(r)
        for g, flags, reds in zip(state.melds[i], state.meld_transparent[i], state.meld_red[i]):
            for k, t, r in zip(g, flags, reds):
                cnt[k] += 1
                glass[k] += bool(t)
                red += bool(r)
        for k, t, r in zip(state.discards[i], state.discard_transparent[i],
                           state.discard_red[i]):
            cnt[k] += 1
            glass[k] += bool(t)
            red += bool(r)
    return cnt, glass, red


def test_conservation():
    for seed in (3, 5, 9):
        eng = E.WaxiziRiichi({"rig": True})
        s = eng.init(seed, {}, 4)
        rng = [random.Random(seed * 10 + i) for i in range(4)]
        for _ in range(4000):
            cnt, glass, red = _physical_counts(s)
            ok(sum(cnt) == 136, "物理牌总数应为 136")
            ok(all(c == 4 for c in cnt), "每种牌应恰好 4 张")
            ok(all(g == 3 for g in glass), "每种透明牌应恰好 3 张")
            ok(red <= 3 and red == sum(s.red_used), "赤 5 数量与记账应一致")
            if eng.is_terminal(s):
                break
            acts = []
            for seat in range(4):
                acts.append(B.tier2_shanten(eng.observe(s, seat), rng[seat]))
            s = eng.step(s, acts)
    print("PASS 牌张守恒：136 / 每种 4 / 透明 3 / 赤 5≤3")


# ---------------------------------------------------------------- 3) 役种
def test_yaku():
    ev = evaluate("2w3w4w 3w4w5w 4t5t6t 6t7t 5s5s 8t", "8t")
    names = {n for n, _h in ev["yaku"]}
    ok("断幺九" in names and "平和" in names, f"应含断幺九+平和，实得 {names}")
    ok(ev["fu"] == 20, f"平和自摸应为 20 符，实得 {ev['fu']}")

    ev = evaluate("1w1w 3w3w 5w5w 7w7w 2t2t 4t4t 6t6t", "6t")
    ok(any(n == "七对子" for n, _ in ev["yaku"]), "七对应成立")

    ev = evaluate("1w9w1t9t1s9s E S W N C F P 1w", "1w")
    ok(ev["yakuman"] >= 1, "国士应为役满")

    ev = evaluate("1w2w3w 4w5w6w 7w8w9w E E E C C", "C")
    names = {n for n, _h in ev["yaku"]}
    ok("混一色" in names and "一气通贯" in names, f"混一色/一气，实得 {names}")

    # 无役：全是副露的断幺，若食断开则不算
    eng = E.WaxiziRiichi({"rig": False, "kuitan": False})
    s = eng.init(1, {}, 4)
    hand = tiles("2w3w4w 3w4w5w 4t5t6t 8t8t")
    melds = ((tiles("6t7t8t"),),)
    s = put(s, s.dealer, hand)
    s = E.replace(s, melds=E.WaxiziRiichi._set(s.melds, s.dealer, melds[0]),
                  meld_types=E.WaxiziRiichi._set(s.meld_types, s.dealer, (E.MELD_CHI,)),
                  meld_transparent=E.WaxiziRiichi._set(
                      s.meld_transparent, s.dealer, (tuple(True for _ in range(3)),)),
                  meld_red=E.WaxiziRiichi._set(
                      s.meld_red, s.dealer, (tuple(False for _ in range(3)),)),
                  last_draw=(s.dealer, E.parse_tile("8t")),
                  discard_total=4, discard_counts=(1, 1, 1, 1))
    ok(eng._evaluate_win(s, s.dealer, E.parse_tile("8t"), True) is None,
       "食断开时无役不应允许和牌")
    print("PASS 役种：断幺/平和/七对/国士/混一色/无役")


# ---------------------------------------------------------------- 4) 符点
def test_points():
    ok(E.base_points(1, 30) == 240, "1 番 30 符基本点 240")
    ok(E.ron_deltas(240, 1, 0, 0, 0)[1] == 1000, "闲家 1 番 30 符荣和 1000")
    ok(E.settle_payments(640, True, 0, 0, 0)[0] == 3900, "庄家 3 番 20 符自摸每家 1300")
    ok(E.base_points(5, 30) == 2000, "5 番满贯 2000")
    ok(E.base_points(6, 30) == 3000, "6 番跳满 3000")
    ok(E.base_points(8, 30) == 4000, "8 番倍满 4000")
    ok(E.base_points(11, 30) == 6000, "11 番三倍满 6000")
    ok(E.base_points(13, 30) == 8000, "13 番役满 8000")
    ok(E.base_points(0, 30, 1) == 8000, "役满倍数 1 → 8000")
    pay = E.settle_payments(8000, True, 0, 0, 0)
    ok(pay[0] == 48000 and sum(pay) == 0, "庄家役满自摸 +48000")
    print("PASS 符点：240/1000/3900/满贯~役满")


# ---------------------------------------------------------------- 5) 立直/振听
def test_riichi_furiten():
    eng = E.WaxiziRiichi({"rig": False})
    s = eng.init(11, {}, 4)
    d = s.dealer
    hand = tiles("2w3w4w 3w4w5w 4t5t6t 6t7t 5s5s 8t")
    s = put(s, d, hand)
    s = E.replace(s, phase=E.PHASE_TURN, to_act=d, wall_pos=60,
                  last_draw=(d, E.parse_tile("8t")),
                  discard_total=4, discard_counts=(1, 1, 1, 1))
    opts = [a for a in eng._legal_turn(s, d) if a.startswith("RIICHI:")]
    ok(bool(opts), "应有立直选项")
    acts = [{"action": "STAY"} for _ in range(4)]
    acts[d] = {"action": opts[0]}
    s2 = eng.step(s, acts)
    ok(s2.scores[d] == 24000, "立直应扣 1000 点")
    ok(s2.riichi_sticks == 1, "立直棒 +1")
    ok(bool(s2.riichi[d]), "立直标记")
    ok(bool(s2.riichi_waits[d]), "立直听牌张应记录")

    # 振听：牌河里躺着自己的听牌张
    seat = (d + 1) % 4
    s3 = put(s2, seat, tiles("2w3w4w 3w4w5w 4t5t6t 6t7t 5s5s"))
    s3 = E.replace(s3, discards=E.WaxiziRiichi._set(
        s3.discards, seat, (E.parse_tile("8t"),)))
    ok(eng._is_furiten(s3, seat), "牌河有听牌张应振听")
    probe = E.replace(s3, phase=E.PHASE_CLAIM, claim_seats=(seat,),
                      claim_mode=E.CLAIM_DISCARD, last_discard=(d, E.parse_tile("8t")))
    ok("HU" not in eng._legal_claim(probe, seat), "振听时不应允许荣和")
    print("PASS 立直/振听")


# ---------------------------------------------------------------- 6) 一炮多响
def test_multi_ron():
    eng = E.WaxiziRiichi({"rig": False})
    s = eng.init(13, {}, 4)
    d = s.dealer
    tenpai = tiles("2w3w4w 3w4w5w 4t5t6t 6t7t 5s5s")
    s = put(s, d, tuple(tenpai) + (E.parse_tile("8t"),))
    a = (d + 1) % 4
    b = (d + 2) % 4
    s = put(s, a, tenpai)
    s = put(s, b, tenpai)
    s = E.replace(s, phase=E.PHASE_TURN, to_act=d, wall_pos=60,
                  last_draw=(d, E.parse_tile("8t")),
                  discard_total=4, discard_counts=(1, 1, 1, 1))
    acts = [{"action": "STAY"} for _ in range(4)]
    acts[d] = {"action": "DISCARD:8t"}
    s2 = eng.step(s, acts)
    ok(s2.phase == E.PHASE_CLAIM, "打出 8t 后应进入响应")
    ok(a in s2.claim_seats and b in s2.claim_seats, "两家都应能荣和")
    acts = [{"action": "STAY"} for _ in range(4)]
    acts[a] = {"action": "HU"}
    acts[b] = {"action": "HU"}
    s3 = eng.step(s2, acts)
    ok(len(s3.last_result[2]) == 2, "应记录两家荣和")
    ok(sum(s3.scores) == 100000, "一炮多响后仍零和")
    paid = sum(e["points"] for e in s3.last_result[2])
    ok(s3.scores[d] == 25000 - paid, f"放铳者应付两家合计 {paid}")
    print("PASS 一炮多响：两家同时和、零和")


# ---------------------------------------------------------------- 7) 鸣牌
def test_calls():
    eng = E.WaxiziRiichi({"rig": False})
    s = eng.init(17, {}, 4)
    d = s.dealer
    seat = (d + 1) % 4
    s = put(s, d, tiles("1w9w9w 9t9t9t 9s9s9s E E E"))
    s = put(s, seat, tiles("2w3w 4t5t6t 7t8t9t 1s1s"))
    s = E.replace(s, phase=E.PHASE_TURN, to_act=d, wall_pos=60,
                  last_draw=(d, E.parse_tile("9s")),
                  discard_total=4, discard_counts=(1, 1, 1, 1))
    acts = [{"action": "STAY"} for _ in range(4)]
    acts[d] = {"action": "DISCARD:1w"}
    s2 = eng.step(s, acts)
    chis = [x for x in eng._legal_claim(s2, seat) if x.startswith("CHI:")]
    ok(bool(chis), "上家打 1w 应能吃")
    acts = [{"action": "STAY"} for _ in range(4)]
    acts[seat] = {"action": chis[0]}
    s3 = eng.step(s2, acts)
    ok(s3.melds[seat] and s3.meld_types[seat][0] == E.MELD_CHI, "吃后应有一组顺子")
    ok(s3.to_act == seat, "吃后应由吃牌者出牌")

    # 暗杠：手里四张同牌
    s = put(s, seat, tiles("5t5t5t5t 2w3w4w 6w7w8w 1s1s"))
    s = E.replace(s, phase=E.PHASE_TURN, to_act=seat, wall_pos=60,
                  last_draw=(seat, E.parse_tile("5t")),
                  discard_total=4, discard_counts=(1, 1, 1, 1))
    ok("GANG:5t" in eng._legal_turn(s, seat), "四张同牌应有暗杠")
    before = s.dora_count
    s2 = eng.step(s, [{"action": "GANG:5t"} if i == seat else {"action": "STAY"}
                      for i in range(4)])
    ok(s2.meld_types[seat][0] == E.MELD_ANGANG, "暗杠成立")
    ok(s2.dora_count == before + 1, "暗杠后翻宝牌")
    print("PASS 鸣牌：吃/暗杠/翻宝牌")


# ---------------------------------------------------------------- 8) 流局
def test_draw():
    eng = E.WaxiziRiichi({"rig": False})
    s = eng.init(19, {}, 4)
    tenpai = tiles("2w3w4w 3w4w5w 4t5t6t 6t7t 5s5s")
    noten = tiles("1w4w7w 1t4t7t 1s4s7s E S W N")
    for i in range(4):
        s = put(s, i, tenpai if i == 0 else noten)
    s2 = eng._finish_draw(s, "荒牌")
    ok(s2.scores[0] == 28000, "唯一听牌家应 +3000")
    ok(all(s2.scores[i] == 24000 for i in range(1, 4)), "三家未听各 -1000")
    ok(sum(s2.scores) == 100000, "流局零和")
    print("PASS 流局：听牌料 3000 / 零和")


# ---------------------------------------------------------------- 9) 隐私
def test_privacy():
    eng = E.WaxiziRiichi({"rig": True})
    s = eng.init(23, {}, 4)
    for seat in range(4):
        obs = eng.observe(s, seat)
        for p in obs["visible"]["players"]:
            if p["seat"] == seat:
                continue
            ok(len(p["hand_view"]) == p["hand_count"], "手牌视图长度应等于手牌数")
            ok(p["hand_view"].count("?") == p["opaque_count"], "暗牌应只用 ? 占位")
            ok(all(t != "?" for t in p["open_tiles"]), "明牌列表不应含 ?")
    print("PASS 隐私：别家暗牌不泄露")


# ---------------------------------------------------------------- 10) 赖子
def test_joker():
    eng = E.WaxiziRiichi({"rig": False, "joker": True, "joker_han_cap": 1})
    s = eng.init(29, {}, 4)
    d = s.dealer
    hand = tiles("2w3w C 4w5w6w 2t3t4t 6s7s8s 5s5s")
    s = put(s, d, hand)
    s = E.replace(s, phase=E.PHASE_TURN, to_act=d, wall_pos=60,
                  last_draw=(d, E.parse_tile("5s")),
                  discard_total=4, discard_counts=(1, 1, 1, 1))
    ev = eng._evaluate_win(s, d, E.parse_tile("5s"), True)
    ok(ev is not None, "赖子应能补成顺子并和牌")
    ok(ev["han"] <= 1, f"赖子番数应封顶 1，实得 {ev['han']}")
    ok(ev["aka"] == 0, "这手没有赤 5")
    legal = eng._legal_turn(s, d)
    ok(not any(a.startswith("DISCARD:C") for a in legal), "赖子不能打出")
    ok(not any(a.startswith("RIICHI:C") for a in legal), "持赖子不能立直")
    probe = E.replace(s, phase=E.PHASE_CLAIM, claim_seats=(1,),
                      claim_mode=E.CLAIM_DISCARD, last_discard=(d, E.parse_tile("C")))
    ok(eng._legal_claim(probe, 1) == [E.PASS], "打出的赖子不能被吃碰杠胡")

    # 赖子凑成役满也只按 8 番（倍满）结算
    eng2 = E.WaxiziRiichi({"rig": False, "joker": True, "joker_han_cap": 8})
    s2 = eng2.init(31, {}, 4)
    d2 = s2.dealer
    s2 = put(s2, d2, tiles("1w9w1t9t1s9s E S W N F P C C"))
    s2 = E.replace(s2, phase=E.PHASE_TURN, to_act=d2, wall_pos=60,
                   last_draw=(d2, E.parse_tile("C")),
                   discard_total=4, discard_counts=(1, 1, 1, 1))
    ev2 = eng2._evaluate_win(s2, d2, E.parse_tile("C"), True)
    ok(ev2 is not None and ev2["yakuman"] == 0 and ev2["han"] == 8,
       "赖子国士应压成 8 番倍满")
    ok(ev2["base"] == 4000, "8 番基本点应为 4000")
    print("PASS 赖子：补顺/封顶/禁打/役满压回倍满")


# ---------------------------------------------------------------- 11) 盘间准备门
def test_ready_gate():
    eng = E.WaxiziRiichi({"rig": False})
    s = eng.init(37, {}, 4)
    s = E.replace(s, phase=E.PHASE_OVER, last_result=(0, "荒牌", (), None))
    for seat in range(4):
        ok(eng._legal(s, seat) == [E.READY, E.STAY], "本盘结束四家应可 READY/STAY")
    # STAY 不会推进，也不会清掉已准备标记
    s2 = eng.step(s, [{"action": "STAY"}] * 4)
    ok(s2.phase == E.PHASE_OVER and s2.hand_no == s.hand_no, "全 STAY 不应开下一盘")
    ok(sum(s2.next_ready) == 0, "STAY 不应被记成已准备")
    s3 = eng.step(s2, [{"action": "READY"}] + [{"action": "STAY"}] * 3)
    ok(s3.hand_no == s.hand_no and sum(s3.next_ready) == 1, "单家 READY 应停在结算页")
    ok(eng.observe(s3, 0)["visible"]["ready_count"] == 1, "观战应看到 1/4 已准备")
    ok(eng._legal(s3, 0) == [E.STAY], "已准备的家不应再被要求 READY")
    s4 = eng.step(s3, [{"action": "STAY"}] + [{"action": "READY"}] * 3)
    ok(s4.hand_no == s.hand_no + 1 and s4.phase != E.PHASE_OVER, "四家齐 READY 应自动发下一盘")
    ok(sum(s4.next_ready) == 0, "新盘准备标记应清零")

    # 配置关闭：退回原来的“结算后直接下一盘”
    eng2 = E.WaxiziRiichi({"rig": False, "next_hand_ready": False})
    s5 = eng2.init(41, {}, 4)
    s5 = E.replace(s5, phase=E.PHASE_OVER, last_result=(0, "荒牌", (), None))
    ok(eng2._legal(s5, 0) == [E.STAY], "关闭准备门后只应给 STAY")
    s6 = eng2.step(s5, [{"action": "STAY"}] * 4)
    ok(s6.hand_no == s5.hand_no + 1 and s6.phase != E.PHASE_OVER, "关闭准备门应直接开下一盘")

    # 最后一盘没有下一盘，不应再要求准备
    s7 = E.replace(s, hand_no=4, next_ready=(False, False, False, False))
    ok(eng._legal(s7, 0) == [E.STAY], "最后一盘结束不应再给 READY")
    s8 = eng.step(s7, [{"action": "STAY"}] * 4)
    ok(s8.match_done, "最后一盘结束应直接收局")
    print("PASS 盘间准备：READY 四家齐发牌 / STAY 不推进 / 可配置关闭 / 末盘直接收局")


# ---------------------------------------------------------------- 12) 自对弈
def test_selfplay():
    for seed in range(5):
        eng = E.WaxiziRiichi({"rig": True})
        s = eng.init(seed, {}, 4)
        rng = [random.Random(seed * 31 + i) for i in range(4)]
        hands = 0
        for _ in range(20000):
            if eng.is_terminal(s):
                break
            acts = []
            for seat in range(4):
                bot = B.tier2_shanten if (seed + seat) % 2 else B.tier1_balanced
                acts.append(bot(eng.observe(s, seat), rng[seat]))
            before = s.hand_no
            s = eng.step(s, acts)
            if s.phase == E.PHASE_OVER and s.last_result and s.last_result[0] == before:
                hands += 1
                ok(sum(s.scores) + s.riichi_sticks * 1000 == 100000,
                   f"seed {seed} 第 {before} 盘零和被破坏")
        ok(eng.is_terminal(s), f"seed {seed} 未跑到终局")
        ok(sum(s.scores) == 100000, f"seed {seed} 终局总分应为 100000")
        ok(hands >= 4, f"seed {seed} 至少应打完 4 盘")
    print("PASS 自对弈：5 seeds 跑满东风战、零和")


# ------------------------------------------------------- 11) 仅本座可见的辅助分析
def test_analysis():
    import json

    def dump(a):
        return json.dumps(a, sort_keys=True, ensure_ascii=False)

    eng = E.WaxiziRiichi({"rig": True})
    s = eng.init(41, {}, 4)
    rng = [random.Random(41 * 7 + i) for i in range(4)]
    for _ in range(12):
        acts = [B.tier1_balanced(eng.observe(s, seat, with_analysis=False), rng[seat])
                for seat in range(4)]
        s = eng.step(s, acts)
        if eng.is_terminal(s):
            break
    seat = s.to_act
    an1 = eng.observe(s, seat)["you"]["analysis"]
    ok(an1 is not None, "轮到本座时 analysis 不应为 None")
    an2 = eng.observe(s, seat)["you"]["analysis"]
    ok(dump(an1) == dump(an2), "同 seed 同局面 analysis 必须逐字一致")
    ok(isinstance(an1.get("text"), str) and an1["text"], "analysis 应含人话 text")
    ok("?" not in dump(an1), "analysis 不应出现 ? 占位或泄露暗牌")

    # 信息集等价：只打乱「别家暗牌」的排列，本座 analysis 不应有任何变化
    hands = [list(h) for h in s.hands]
    slots = [(i, idx) for i in range(4) if i != seat
             for idx, t in enumerate(s.hand_transparent[i]) if not t]
    kinds = [hands[i][idx] for i, idx in slots]
    rotated = kinds[1:] + kinds[:1]
    for (i, idx), k in zip(slots, rotated):
        hands[i][idx] = k
    s2 = E.replace(s, hands=tuple(tuple(h) for h in hands))
    an3 = eng.observe(s2, seat)["you"]["analysis"]
    ok(dump(an1) == dump(an3), "analysis 不得依赖别家暗牌（信息集口径）")

    # 观察不应改变对局指纹（analysis 不入 hash）
    h_before = eng.hash(s)
    eng.observe(s, seat)
    ok(eng.hash(s) == h_before, "observe 不应改变对局 hash")

    # 观战不带 analysis，且不含私有信息
    spec = eng.spectate(s)
    ok("analysis" not in json.dumps(spec, ensure_ascii=False), "观战不应含 analysis")
    print("PASS 辅助分析：同 seed 确定 / 不依赖别家暗牌 / 不改 hash / 含人话")


def main():
    test_deal()
    test_reproducible()
    test_conservation()
    test_yaku()
    test_points()
    test_riichi_furiten()
    test_multi_ron()
    test_calls()
    test_draw()
    test_privacy()
    test_joker()
    test_ready_gate()
    test_analysis()
    test_selfplay()
    print(f"\nALL PASS ({PASSED} assertions)")


if __name__ == "__main__":
    main()
