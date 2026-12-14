"""斗地主内置基线 bot：随机 / 手数贪心 / 手数规划三档。

契约：handler(obs: dict, rng: Random) -> {"action": "<BID:n|PLAY:xxx|PASS|STAY>"}
  - obs 来自内核 observe；非当前手 legal_actions 只有 "STAY"，原样返回即可。
  - 随机性只用入参 rng，保证同 seed 可复现。
  - 动作必须落在 legal_actions 内，否则内核兜底成「过」或最小单张。

规则实现在同目录 engine.py，这里按文件路径装载复用（插件装载器按文件加载，
没有包上下文，不能用相对 import）。

三档强度：
  - tier0_random：合法动作随机挑，叫分随机。只用来验证接入与冒烟。
  - tier1_greedy：叫分看王/2/炸弹；出牌只做「最小可压 + 领出最长链」，不会配合。
  - tier2_planner：手数规划（每次出牌后剩几手）+ 农民不压队友 + 对手报单时避免送单张
    + 炸弹留到关键手，接近人类中上水平。
"""
from __future__ import annotations

import importlib.util
import os
import sys
from collections import Counter


def _load_engine():
    """按文件路径装载同目录 engine.py（幂等）。"""
    name = "_arena_ddz_engine_for_bots"
    mod = sys.modules.get(name)
    if mod is not None:
        return mod
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine.py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


E = _load_engine()


# ---------------------------------------------------------------- 通用小工具

def _hand(obs: dict) -> list[int]:
    return list(E.parse_cards("".join(obs.get("you", {}).get("hand") or [])))


def _plays(legal: list[str]) -> list[tuple[str, tuple[int, ...], tuple]]:
    """legal_actions 里的出牌项 -> (action, cards, combo)。"""
    out = []
    for act in legal:
        if not act.startswith("PLAY:"):
            continue
        cards = E.parse_cards(act[5:])
        combo = E.classify(cards)
        if combo is not None:
            out.append((act, cards, combo))
    return out


def _is_bomb(combo) -> bool:
    return combo[0] in (E.BOMB, E.ROCKET)


def _bid_from_power(power: int, legal: list[str]) -> str:
    want = 0
    if power >= 13:
        want = 3
    elif power >= 9:
        want = 2
    elif power >= 6:
        want = 1
    for v in (want, min(want, 2), min(want, 1)):
        tok = f"BID:{v}"
        if tok in legal:
            return tok
    return "BID:0" if "BID:0" in legal else legal[0]


_MIN_CACHE: dict[tuple[int, ...], int] = {}


def _min_hands(cards) -> int:
    """粗估这手牌还要出几手才能走完（先抽长链，再算三/对/单）。越小越好。"""
    key = tuple(sorted(cards))
    hit = _MIN_CACHE.get(key)
    if hit is not None:
        return hit
    rest = list(key)
    plays = 0
    # 1) 反复抽最长链（顺子/连对/飞机），一次能走越多张越好
    while True:
        best = None
        for c in E.legal_plays(tuple(rest)):
            combo = E.classify(c)
            if combo is None or combo[0] not in (E.STRAIGHT, E.PAIRS, E.PLANE,
                                                E.PLANE1, E.PLANE2):
                continue
            k = (len(c), -combo[1])
            if best is None or k > best[0]:
                best = (k, c)
        if best is None:
            break
        drop = Counter(best[1])
        rest = sorted((Counter(rest) - drop).elements())
        if not rest:
            _MIN_CACHE[key] = plays + 1
            return plays + 1
        plays += 1
        if plays > 12:
            break
    cnt = Counter(rest)
    bombs = sum(1 for r in cnt if cnt[r] == 4)
    for r in [r for r in cnt if cnt[r] == 4]:
        del cnt[r]
    triples = [r for r in cnt if cnt[r] == 3]
    pairs = [r for r in cnt if cnt[r] == 2]
    singles = [r for r in cnt if cnt[r] == 1]
    plays += bombs + len(triples)
    # 三带二 / 三带一 吃掉一部分带牌
    eat_pairs = min(len(pairs), len(triples))
    pairs = pairs[eat_pairs:]
    eat_singles = min(len(singles), len(triples) - eat_pairs)
    singles = singles[eat_singles:]
    plays += len(pairs) + len(singles)
    _MIN_CACHE[key] = plays
    return plays


def _opponents(obs: dict, seat: int) -> list[dict]:
    players = obs.get("visible", {}).get("players") or []
    landlord = obs.get("visible", {}).get("landlord", -1)
    me_landlord = seat == landlord
    out = []
    for p in players:
        if p.get("seat") == seat:
            continue
        is_opp = me_landlord or p.get("landlord")
        if is_opp:
            out.append(p)
    return out


def _teammate(obs: dict, seat: int) -> int | None:
    players = obs.get("visible", {}).get("players") or []
    landlord = obs.get("visible", {}).get("landlord", -1)
    if landlord < 0 or seat == landlord:
        return None
    for p in players:
        s = p.get("seat")
        if s != seat and s != landlord:
            return s
    return None


def _cards_left(obs: dict) -> dict[int, int]:
    return {p.get("seat"): p.get("cards_left", 0)
            for p in obs.get("visible", {}).get("players") or []}


# ---------------------------------------------------------------- 一档：随机

def tier0_random(obs: dict, rng=None) -> dict:
    legal = obs.get("legal_actions") or ["STAY"]
    if legal == ["STAY"]:
        return {"action": "STAY"}
    bids = [a for a in legal if a.startswith("BID:")]
    if bids:
        return {"action": "BID:0"}
    return {"action": rng.choice(legal) if rng is not None else legal[0]}


# ---------------------------------------------------------------- 二档：贪心

def tier1_greedy(obs: dict, rng=None) -> dict:
    legal = obs.get("legal_actions") or ["STAY"]
    if legal == ["STAY"]:
        return {"action": "STAY"}
    seat = obs.get("you", {}).get("seat", 0)
    hand = _hand(obs)
    if any(a.startswith("BID:") for a in legal):
        return {"action": _bid_from_power(E.hand_strength(hand), legal)}

    plays = _plays(legal)
    if not plays:
        return {"action": "PASS" if "PASS" in legal else legal[0]}
    # 能一把走完就走
    for act, cards, combo in plays:
        if len(cards) == len(hand):
            return {"action": act}
    must = obs.get("visible", {}).get("must_beat")
    if must is None:
        # 领出：最长的链 > 最小的对/单，不主动扔炸弹
        normal = [p for p in plays if not _is_bomb(p[2])] or plays
        act, cards, combo = max(normal, key=lambda p: (len(p[1]), -p[2][1]))
        return {"action": act}
    # 跟牌：最小能压的，不动炸弹（对手剩 2 张以内才考虑）
    normal = [p for p in plays if not _is_bomb(p[2])]
    if normal:
        act, cards, combo = min(normal, key=lambda p: (len(p[1]), p[2][1]))
        return {"action": act}
    opp_min = min((v for k, v in _cards_left(obs).items() if k != seat), default=99)
    if opp_min <= 2:
        return {"action": plays[0][0]}
    return {"action": "PASS" if "PASS" in legal else plays[0][0]}


# ---------------------------------------------------------------- 三档：手数规划

def _lead_options(obs: dict, seat: int, hand: list[int],
                  plays: list[tuple[str, tuple[int, ...], tuple]]) -> list[tuple]:
    """给每个领出候选打分：(代价, 出牌张数倒序, 主牌) 作为排序键。"""
    left = _cards_left(obs)
    opp = _opponents(obs, seat)
    mate = _teammate(obs, seat)
    min_opp = min((left.get(p["seat"], 20) for p in opp), default=20)
    scored = []
    # 候选太多没意义：先按「张数多、主牌小」取前 48 个，再加上所有能走完的
    ranked = sorted(plays, key=lambda p: (-len(p[1]), p[2][1]))
    cands = [p for p in ranked[:48]]
    for p in plays:
        if len(p[1]) == len(hand) and p not in cands:
            cands.append(p)
    for act, cards, combo in cands:
        rest = Counter(hand)
        rest.subtract(cards)
        rem = sorted(rest.elements())
        if any(v < 0 for v in rest.values()):
            continue
        cost = _min_hands(rem) if rem else 0
        if _is_bomb(combo):
            cost += 3                      # 炸弹留着更值钱
        if min_opp <= 2 and combo[2] == 1:
            cost += 4                      # 对手报单时别送单张
        if mate is not None and left.get(mate, 20) == 1 and combo[2] == 1:
            cost -= 2                      # 队友报单：给个单张让他接
        scored.append((cost, -combo[2], combo[1], act))
    scored.sort()
    return scored


def _follow_options(obs: dict, seat: int, hand: list[int],
                    plays: list[tuple[str, tuple[int, ...], tuple]]) -> list[tuple]:
    left = _cards_left(obs)
    opp_min = min((left.get(p["seat"], 20) for p in _opponents(obs, seat)), default=20)
    cnt = Counter(hand)
    scored = []
    for act, cards, combo in plays:
        rest = Counter(hand)
        rest.subtract(cards)
        rem = sorted(rest.elements())
        if any(v < 0 for v in rest.values()):
            continue
        cost = _min_hands(rem) if rem else 0
        if _is_bomb(combo):
            cost += 6 if opp_min > 3 else 1        # 对手快赢了才舍得炸
        # 拆炸弹出牌要罚：手里四张同点却拿其中几张去凑牌
        broke = sum(1 for r in {*cards} if cnt[r] == 4 and combo[0] != E.BOMB)
        cost += broke * 2
        scored.append((cost, combo[2], combo[1], act))
    scored.sort()
    return scored


def tier2_planner(obs: dict, rng=None) -> dict:
    legal = obs.get("legal_actions") or ["STAY"]
    if legal == ["STAY"]:
        return {"action": "STAY"}
    seat = obs.get("you", {}).get("seat", 0)
    hand = _hand(obs)
    if any(a.startswith("BID:") for a in legal):
        return {"action": _bid_from_power(E.hand_strength(hand) + 1, legal)}

    plays = _plays(legal)
    if not plays:
        return {"action": "PASS" if "PASS" in legal else legal[0]}
    for act, cards, combo in plays:
        if len(cards) == len(hand):
            return {"action": act}          # 一把走完，先赢再说

    visible = obs.get("visible", {})
    must = visible.get("must_beat")
    if must is None:
        opts = _lead_options(obs, seat, hand, plays)
        return {"action": opts[0][3] if opts else plays[0][0]}

    # 跟牌：队友出的牌一般不压，除非自己马上能走完
    last = visible.get("last_play") or {}
    leader = last.get("seat")
    mate = _teammate(obs, seat)
    if leader == mate:
        left = _cards_left(obs)
        if left.get(mate, 20) <= 2 or len(hand) > 2:
            return {"action": "PASS" if "PASS" in legal else plays[0][0]}

    opts = _follow_options(obs, seat, hand, plays)
    if not opts:
        return {"action": "PASS" if "PASS" in legal else legal[0]}
    best = opts[0]
    # 只有炸弹能压时：对手确实快赢了才炸，否则过
    if all(_is_bomb(p[2]) for p in plays):
        left = _cards_left(obs)
        opp_min = min((left.get(p["seat"], 20) for p in _opponents(obs, seat)), default=20)
        if opp_min > 2 and len(hand) > 5:
            return {"action": "PASS" if "PASS" in legal else best[3]}
    return {"action": best[3]}
