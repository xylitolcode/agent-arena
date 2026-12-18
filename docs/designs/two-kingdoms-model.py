"""双王共治 · 数值标定模型（只算经济盘：牌堆供给 vs 王命槽位需求 vs 圣债）。

运行：python docs/designs/two-kingdoms-model.py
不含事件、不含轨道、不含人物牌，用一个「贪心但不会规划」的基线策略
验证：牌够不够、期限来不来得及、圣债还得了还不了。
"""
import random
from collections import Counter

TURNS = 40
HAND_CAP = 6
PLAYS_PER_PLAYER_PER_TURN = 2
ARRIVALS = list(range(1, 35, 3))   # 第 1,4,7,...,34 朝会各翻一张王命，共 12 张
DEBT_TOTAL = 20          # 圣债点数
GOLD_PER_DEBT_CARD = 2   # 1 张金币抵 2 点债
DEBT_CARD = "金币"

INNER_DECK = {"金币": 11, "粮草": 5, "工匠": 3, "人情": 3, "药草": 2}
OUTER_DECK = {"兵员": 7, "密探": 5, "军粮": 4, "佣兵": 4, "使节": 3, "囚犯": 1}

# (id, 名称, 期限, 内务槽位, 外务槽位)；第一张 R00 固定先出，其余按 seed 洗牌
ORDERS = [
    ("R00", "登基周年", 4, ["金币"], ["兵员"]),
    ("R01", "长廊烤全牛", 4, ["金币", "粮草"], ["使节"]),
    ("R02", "边旗挂城门", 5, ["粮草"], ["兵员", "兵员", "军粮"]),
    ("R03", "三颗脑袋", 4, ["人情"], ["囚犯", "密探"]),
    ("R04", "比教廷还高的钟楼", 6, ["金币", "工匠"], ["兵员", "佣兵"]),
    ("R05", "阿兹兰星图", 4, ["药草"], ["密探", "使节"]),
    ("R06", "丰收祭三天三夜", 4, ["粮草", "粮草"], ["佣兵"]),
    ("R07", "国王的生日舞会", 4, ["金币", "人情"], ["使节"]),
    ("R08", "火刑柱上的异端", 4, ["工匠"], ["密探", "兵员"]),
    ("R09", "征讨霜原", 5, ["粮草", "工匠"], ["兵员", "兵员", "军粮"]),
    ("R10", "私掠许可证", 5, ["金币"], ["兵员", "佣兵", "军粮"]),
    ("R11", "皇家陵寝", 6, ["金币", "粮草"], ["兵员", "佣兵"]),
    ("R12", "清洗宫廷", 4, ["药草"], ["密探", "密探"]),
    ("R13", "丝绸与天鹅绒", 4, ["金币", "人情"], ["佣兵"]),
    ("R14", "炼金术士的进贡", 4, ["药草", "金币"], ["密探"]),
    ("R15", "地下密室", 5, ["工匠"], ["密探", "兵员"]),
]


def check_supply():
    draws = TURNS  # 每人 40 抽
    print("=== 供给 vs 每局期望需求 ===")
    inner_need = Counter()
    outer_need = Counter()
    # 每局只翻 len(ARRIVALS) 张：R00 固定，其余从池子里按比例期望
    ratio = (len(ARRIVALS) - 1) / (len(ORDERS) - 1)
    _, _, _, a0, b0 = ORDERS[0]
    inner_need.update(a0)
    outer_need.update(b0)
    for _, _, _, a, b in ORDERS[1:]:
        for k in a:
            inner_need[k] += ratio
        for k in b:
            outer_need[k] += ratio
    debt_gold = DEBT_TOTAL // GOLD_PER_DEBT_CARD
    for side, deck, need in (("内务", INNER_DECK, inner_need), ("外务", OUTER_DECK, outer_need)):
        total = sum(deck.values())
        print(f"[{side}] 牌堆 {total} 张，40 抽期望：")
        for k, n in deck.items():
            exp = draws * n / total
            d = need.get(k, 0) + (debt_gold if (side == "内务" and k == DEBT_CARD) else 0)
            mark = "  <-- 超了" if d > exp else ""
            print(f"  {k:4s} 供给 {exp:5.1f}  需求 {d:5.1f}  余 {exp - d:+5.1f}{mark}")
    slots = sum(inner_need.values()) + sum(outer_need.values())
    print(f"每局期望槽位 {slots:.1f} + 还债 {debt_gold} 张 = {slots + debt_gold:.1f} 次出牌，"
          f"40 朝会共抽 {draws * 2} 张（占用 {(slots + debt_gold) / (draws * 2):.0%}）")


def simulate(seed):
    """一个"不聪明但会算牌"的贪心：先对标签出牌，最后一天才允许折算。"""
    rng = random.Random(seed)

    def fresh(deck):
        out = []
        for k, n in deck.items():
            out += [k] * n
        rng.shuffle(out)
        return out

    hands = [[], []]
    decks = [fresh(INNER_DECK), fresh(OUTER_DECK)]
    discards = [[], []]
    rest = list(ORDERS[1:])
    rng.shuffle(rest)
    pending = [ORDERS[0]] + rest
    active = []
    debt = DEBT_TOTAL
    wasted = 0
    for t in range(1, TURNS + 1):
        # 抽牌
        for p in (0, 1):
            if not decks[p]:
                decks[p] = discards[p][:]
                rng.shuffle(decks[p])
                discards[p] = []
            if decks[p]:
                hands[p].append(decks[p].pop())
            if len(hands[p]) > HAND_CAP:
                hands[p].pop(0)  # 弃最旧
                wasted += 1
        # 王命：奇数朝会翻一张（桌上满 2 张就顺延）
        if t in ARRIVALS and pending and len(active) < 2:
            oid, name, dl, a, b = pending.pop(0)
            active.append({"id": oid, "name": name, "rev": t, "due": t + dl - 1,
                           "slots": [list(a), list(b)]})
        active.sort(key=lambda x: x["due"])
        used = [0, 0]
        cap = PLAYS_PER_PLAYER_PER_TURN

        def exact_pass(orders):
            for o in orders:
                for side in (0, 1):
                    while o["slots"][side] and used[side] < cap:
                        cand = [i for i, need in enumerate(o["slots"][side]) if need in hands[side]]
                        if not cand:
                            break
                        i = max(cand, key=lambda i: hands[side].count(o["slots"][side][i]))
                        need = o["slots"][side].pop(i)
                        hands[side].remove(need)
                        discards[side].append(need)
                        used[side] += 1

        def convert_pass(orders):
            for o in orders:
                for side in (0, 1):
                    while o["slots"][side] and used[side] < cap and len(hands[side]) >= 2:
                        pool = [c for c in hands[side] if c != DEBT_CARD] or hands[side]
                        for c in pool[:2]:
                            hands[side].remove(c)
                            discards[side].append(c)
                        o["slots"][side].pop(0)
                        used[side] += 1

        due_today = [o for o in active if o["due"] <= t]
        later = [o for o in active if o["due"] > t]
        # 今天到期的先精确对牌，缺的用折算补；还有余力再管后面的王命
        exact_pass(due_today)
        convert_pass(due_today)
        exact_pass(later)
        # 结算已满的王命
        active = [o for o in active if o["slots"][0] or o["slots"][1]]
        # 还债：留够场上还缺的金币槽位再留 1 张周转，多余的投进债池
        if debt > 0:
            need_gold = sum(o["slots"][0].count(DEBT_CARD) for o in active)
            while debt > 0 and hands[0].count(DEBT_CARD) > need_gold + 1:
                hands[0].remove(DEBT_CARD)
                discards[0].append(DEBT_CARD)
                debt = max(0, debt - GOLD_PER_DEBT_CARD)
        # 期限检查
        for o in active:
            if t >= o["due"]:
                return {"ok": False, "why": "逾期", "turn": t, "debt": debt}
    return {"ok": debt == 0, "why": "债未清" if debt else "", "debt": debt, "wasted": wasted}


if __name__ == "__main__":
    check_supply()
    n = 2000
    stats = Counter()
    fail_turns = []
    for s in range(n):
        r = simulate(s)
        if r["ok"]:
            stats["通关"] += 1
        elif r["why"] == "逾期":
            stats["逾期"] += 1
            fail_turns.append(r["turn"])
        else:
            stats["债未清"] += 1
    print(f"\n=== 贪心基线 × {n} 局（手牌上限 {HAND_CAP}，圣债 {DEBT_TOTAL} 点，王命 {len(ARRIVALS)} 张）===")
    for k, v in stats.items():
        print(f"  {k}: {v} ({v / n:.1%})")
    if fail_turns:
        print(f"  逾期平均发生在第 {sum(fail_turns)/len(fail_turns):.1f} 朝会")