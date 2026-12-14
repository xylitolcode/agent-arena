"""斗地主自检：规则表、枚举自洽、三档 bot 对战、复现、性能。

跑法（仓库根）：
  control-plane/.venv/Scripts/python.exe games/doudizhu/selftest_doudizhu.py
"""
from __future__ import annotations

import os
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, "runner", "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

import engine as E              # noqa: E402
import bots as B                # noqa: E402
from arena_runner import Seat, InProcessBotClient, run_match   # noqa: E402

CFG = {"max_hands": 6, "max_ticks": 900, "max_redeals": 5}
FAIL = []


def check(name: str, ok: bool, extra: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not ok:
        FAIL.append(name)


# ---------------------------------------------------------------- 1) 牌型表
def test_classify() -> None:
    print("[1] 牌型识别与压牌")
    cases = {
        "3": ("single", 3, 1),
        "33": ("pair", 3, 2),
        "333": ("trips", 3, 3),
        "3335": ("trips1", 3, 4),
        "33355": ("trips2", 3, 5),
        "34567": ("straight", 7, 5),
        "3456": None,
        "TJQKA": ("straight", 14, 5),
        "JQKA2": None,            # 顺子不含 2
        "TJQKx": None,            # 顺子不含王
        "334455": ("pairs", 5, 6),
        "33": ("pair", 3, 2),
        "333444": ("plane", 4, 6),
        "33344456": ("plane1", 4, 8),
        "3334445566": ("plane2", 4, 10),
        "333344": ("four2", 3, 6),
        "33334455": ("four22", 3, 8),
        "3333": ("bomb", 3, 4),
        "xX": ("rocket", 17, 2),
        "3456789TJQKA": ("straight", 14, 12),
        "333444555": ("plane", 5, 9),
        "333444555678": ("plane1", 5, 12),
        "34567TJ": None,
        "33334444": ("plane1", 4, 8),   # 拆四张当翅膀，标准允许
        "2233": None,
        "2xX": None,
    }
    bad = []
    for text, want in cases.items():
        got = E.classify(E.parse_cards(text))
        if got != want:
            bad.append((text, want, got))
    check(f"牌型 {len(cases) - len(bad)}/{len(cases)}", not bad, str(bad[:3]))

    def beat(a, b):
        return E.can_beat(E.classify(E.parse_cards(a)), E.classify(E.parse_cards(b)))

    check("4 压 3", beat("4", "3"))
    check("对 5 压 对 4", beat("55", "44"))
    check("炸弹压对子", beat("3333", "55"))
    check("王炸压炸弹", beat("xX", "3333"))
    check("炸弹压不过王炸", not beat("3333", "xX"))
    check("长度不同顺子不能压", not beat("345678", "45678"))
    check("同长顺子比高张", beat("45678", "34567") and not beat("34567", "45678"))
    check("飞机带单比主牌", beat("44455567", "33344456"))


# ---------------------------------------------------------------- 2) 枚举自洽
def test_enumeration() -> None:
    print("[2] 合法出牌枚举")
    import random
    rng = random.Random(2024)
    game = E.Doudizhu()
    problems = []
    max_len = 0
    for trial in range(60):
        st = game.init(trial, CFG, 3)
        guard = 0
        while not game.is_terminal(st) and guard < 900:
            guard += 1
            seat = st.to_act
            legal = game._legal(st, seat)
            if legal == ["STAY"]:
                problems.append("轮到自己却只有 STAY")
                break
            if st.phase == E.BID:
                picks = [a for a in legal if a.startswith("BID:")]
                st = game.step(st, [{"action": rng.choice(picks)}] * 3)
                continue
            plays = [a for a in legal if a.startswith("PLAY:")]
            max_len = max(max_len, len(plays))
            hand = Counter(st.hands[seat])
            for act in plays:
                cards = E.parse_cards(act[5:])
                combo = E.classify(cards)
                if combo is None:
                    problems.append(f"非法牌型 {act}")
                    continue
                if any(hand[r] < cards.count(r) for r in set(cards)):
                    problems.append(f"不在手里 {act}")
                if not E.can_beat(combo, st.must_beat):
                    problems.append(f"压不过 {act} vs {st.must_beat}")
            if st.must_beat is not None and "PASS" not in legal:
                problems.append("该能过却没过")
            if st.must_beat is None and "PASS" in legal:
                problems.append("自由出牌却能过")
            pick = rng.choice(plays) if plays else "PASS"
            st = game.step(st, [{"action": pick}] * 3)
        if guard >= 900:
            problems.append(f"seed {trial} 未跑完")
    check("枚举全合法", not problems, str(problems[:3]))
    check(f"单次候选上限 {max_len} (<400)", max_len < 400)


# ---------------------------------------------------------------- 3) 对战
def _seats(handlers):
    return [Seat(InProcessBotClient(h), name=f"b{i}") for i, h in enumerate(handlers)]


def _match(h0, h1, h2, seed: int):
    game = E.Doudizhu()
    return run_match(game, seed, dict(CFG), _seats([h0, h1, h2]), deadline_ms=200)


def test_matches() -> None:
    print("[3] 三档 bot 对战")
    tiers = {"random": B.tier0_random, "greedy": B.tier1_greedy, "planner": B.tier2_planner}
    bad = []
    slow = 0.0
    for name, h in tiers.items():
        t0 = time.time()
        for seed in range(6):
            res = _match(h, h, h, seed)
            if "disqualified" in res.outcomes or "crash" in res.outcomes:
                bad.append((name, seed, res.outcomes))
            if sum(res.result["scores"]) != 0:
                bad.append((name, seed, "分数不守恒", res.result["scores"]))
        slow = max(slow, (time.time() - t0) / 6)
    check("无非法/无崩溃/分数守恒", not bad, str(bad[:2]))
    check(f"单局平均 {slow:.2f}s (<6s)", slow < 6.0)

    # 档位强弱：planner 打 random，比累计分
    wins = ties = 0
    plan_everywhere = B.tier2_planner
    for seed in range(12):
        res = _match(plan_everywhere, B.tier0_random, B.tier0_random, 1000 + seed)
        s = res.result["scores"]
        if s[0] > 0:
            wins += 1
        elif s[0] == 0:
            ties += 1
    check(f"planner 对两个 random 胜 {wins}/12（+{ties} 平）", wins >= 8, f"wins={wins} ties={ties}")

    wins_g, ties_g = 0, 0
    for seed in range(12):
        res = _match(B.tier1_greedy, B.tier0_random, B.tier0_random, 2000 + seed)
        s = res.result["scores"]
        if s[0] > 0:
            wins_g += 1
        elif s[0] == 0:
            ties_g += 1
    check(f"greedy 对两个 random 胜 {wins_g}/12（+{ties_g} 平）", wins_g >= 7)


def test_mixed_table() -> None:
    print("[4] 混桌：一个 planner 当地主/当农民都要能打")
    bad = []
    for seed in range(8):
        res = _match(B.tier2_planner, B.tier1_greedy, B.tier0_random, 3000 + seed)
        if "disqualified" in res.outcomes or "crash" in res.outcomes:
            bad.append((seed, res.outcomes))
        if sum(res.result["scores"]) != 0:
            bad.append((seed, res.result["scores"]))
    check("混桌无异常", not bad, str(bad[:2]))


# ---------------------------------------------------------------- 5) 复现
def test_replay() -> None:
    print("[5] 同 seed 复现")
    def sig(seed):
        game = E.Doudizhu()
        st = game.init(seed, dict(CFG), 3)
        hashes = [game.hash(st)]
        guard = 0
        while not game.is_terminal(st) and guard < 900:
            guard += 1
            legal = game._legal(st, st.to_act)
            pick = legal[-1] if len(legal) > 1 else legal[0]
            st = game.step(st, [{"action": pick}] * 3)
            hashes.append(game.hash(st))
        return hashes, game.result(st)

    a, ra = sig(42)
    b, rb = sig(42)
    check("hash 序列一致", a == b)
    check("结算一致", ra == rb, f"{ra}")


# ---------------------------------------------------------------- 6) 观察裁剪
def test_observe() -> None:
    print("[6] 观察裁剪（不能手滑把别人的手牌漏出去）")
    game = E.Doudizhu()
    st = game.init(5, dict(CFG), 3)
    leaks = []
    for seat in range(3):
        obs = game.observe(st, seat)
        text = repr(obs["visible"])
        for other in range(3):
            if other == seat:
                continue
            mine = sorted(Counter(st.hands[seat]) & Counter(st.hands[other]))
            # 只允许「公共已知」的点数出现，不能出现完整手牌字符串
            if obs["visible"].get("phase") == E.BID and E.cards_str(st.hands[other]) in text:
                leaks.append((seat, other))
        if obs["you"]["hand"] and len(obs["you"]["hand"]) != 17:
            leaks.append((seat, "hand size"))
    check("无手牌泄漏", not leaks, str(leaks))
    # 终局才给 reveal
    st2 = st
    guard = 0
    while not game.is_terminal(st2) and guard < 900:
        guard += 1
        legal = game._legal(st2, st2.to_act)
        st2 = game.step(st2, [{"action": legal[-1]}] * 3)
    last = game.observe(st2, 0)["visible"]["last_result"]
    check("终局给 reveal", bool(last and last.get("reveal")))


if __name__ == "__main__":
    test_classify()
    test_enumeration()
    test_matches()
    test_mixed_table()
    test_replay()
    test_observe()
    print("\n" + ("全部通过" if not FAIL else f"{len(FAIL)} 项失败: {FAIL}"))
    sys.exit(1 if FAIL else 0)
