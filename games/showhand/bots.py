"""梭哈内置基线 bot：随机 / 紧手 / 激进三档。

契约：handler(obs: dict, rng: Random) -> {"action": "<FOLD|CHECK|CALL|RAISE:xxx>"}
  - obs 来自内核 observe；非当前手 legal_actions 只有 "STAY"，原样返回即可。
  - 随机性只用入参 rng，保证同 seed 可复现。
  - 动作必须落在 legal_actions 内，否则内核兜底成 check/fold。

梭哈比德州多一层信息：**对手的明牌是公开的**。所以三档都做了「自己明牌 vs 对手明牌」的比较，
强档还会拿明牌对子/三条判断自己是不是领先。

三档强度：
  - tier0_random：合法动作里随机挑，面对大注一半弃牌。
  - tier1_tight：按现成牌力（暗牌+明牌粗评）+ 明牌压制情况决定弃/跟/加，偏紧。
  - tier2_aggressive：底池赔率 + 明牌领先度，强牌加压、落后但赔率合适时跟，弱牌留一点诈唬。
"""
from __future__ import annotations

RANK_ORDER = "23456789TJQKA"

# 成手牌强度（0..8）转 0..1 的粗刻度
_HAND_STRENGTH = {
    "high_card": 0.12,
    "pair": 0.38,
    "two_pair": 0.58,
    "trips": 0.72,
    "straight": 0.82,
    "flush": 0.86,
    "full_house": 0.93,
    "quads": 0.97,
    "straight_flush": 1.0,
}


def _rank(ch: str) -> int:
    return RANK_ORDER.index(ch.upper()) + 2


def _up_key(cards: list[str]) -> tuple[int, int]:
    """明牌强度键：(最大点数, 该牌花色强度 s>h>d>c)。"""
    if not cards:
        return (0, -1)
    suits = {"s": 3, "h": 2, "d": 1, "c": 0}
    return max((_rank(c[0]), suits.get(c[1].lower(), 0)) for c in cards)


def _up_pressure(obs: dict) -> float:
    """明牌压制度 -1..1：自己的最大明牌 vs 全场最好的对手明牌。"""
    you = obs.get("you") or {}
    visible = obs.get("visible") or {}
    mine = _up_key(list(you.get("up") or []))
    best_other = (0, -1)
    best_other_cards: list[str] = []
    for p in visible.get("players") or []:
        if p.get("seat") == you.get("seat"):
            continue
        if p.get("folded"):
            continue
        key = _up_key(list(p.get("up") or []))
        if key > best_other:
            best_other = key
            best_other_cards = list(p.get("up") or [])
    if mine[0] == 0:
        return 0.0
    if mine > best_other:
        return 0.6
    if mine == best_other:
        return 0.0
    return -0.45


def _pair_on_board(cards: list[str]) -> int:
    """明牌里出现的最大重复张数（0 表示无对）。"""
    counts: dict[int, int] = {}
    for c in cards:
        r = _rank(c[0])
        counts[r] = counts.get(r, 0) + 1
    return max(counts.values()) if counts else 0


def _strength(obs: dict) -> float:
    you = obs.get("you") or {}
    visible = obs.get("visible") or {}
    base = _HAND_STRENGTH.get(you.get("made_hand", "high_card"), 0.15)
    # 明牌压制：领先加分、被压减分（幅度不大，别让 bot 只看明牌）
    base += _up_pressure(obs) * 0.12
    # 明牌已有对子/三条：成牌概率显著提升
    n_up = _pair_on_board(list(you.get("up") or []))
    if n_up >= 3:
        base += 0.12
    elif n_up == 2:
        base += 0.06
    # 已经看到 4 张以上还没成对，往后成牌空间变小
    cards_seen = len(you.get("hole") or []) + len(you.get("up") or [])
    if cards_seen >= 4 and base < 0.3:
        base -= 0.05
    return max(0.0, min(1.0, base))


def _pick(legal: list[str], want: str, fallback: str) -> str:
    return want if want in legal else (fallback if fallback in legal else legal[0])


def _raise_option(legal: list[str]) -> str | None:
    for token in ("RAISE:half", "RAISE:min", "RAISE:pot", "RAISE:allin"):
        if token in legal:
            return token
    return None


def tier0_random(obs: dict, rng=None) -> dict:
    """随机：合法动作里挑，面对大注一半概率弃牌。"""
    legal = obs.get("legal_actions") or ["CHECK"]
    if legal == ["STAY"]:
        return {"action": "STAY"}
    you = obs.get("you") or {}
    to_call = int(you.get("to_call") or 0)
    stack = max(1, int(you.get("stack") or 1))
    if "FOLD" in legal and to_call > stack * 0.25 and rng is not None and rng.random() < 0.5:
        return {"action": "FOLD"}
    return {"action": rng.choice(legal) if rng is not None else legal[0]}


def tier1_tight(obs: dict, rng=None) -> dict:
    """紧手：牌力不够就不跟，牌力够才加注。"""
    legal = obs.get("legal_actions") or ["CHECK"]
    if legal == ["STAY"]:
        return {"action": "STAY"}
    visible = obs.get("visible") or {}
    you = obs.get("you") or {}
    strength = _strength(obs)
    to_call = int(you.get("to_call") or 0)
    pot = max(1, int(visible.get("pot") or 1))
    raise_opt = _raise_option(legal)

    if to_call == 0:
        if strength >= 0.62 and raise_opt:
            return {"action": raise_opt}
        return {"action": _pick(legal, "CHECK", "CHECK")}

    price = to_call / (pot + to_call)
    if strength >= 0.74 and raise_opt:
        return {"action": raise_opt}
    if strength >= price + 0.14:
        return {"action": _pick(legal, "CALL", "CHECK")}
    if strength < 0.30 or price > 0.42:
        return {"action": _pick(legal, "FOLD", "CHECK")}
    return {"action": _pick(legal, "CALL", "CHECK")}


def tier2_aggressive(obs: dict, rng=None) -> dict:
    """激进：底池赔率 + 明牌领先度，强牌加压，落后留诈唬。"""
    legal = obs.get("legal_actions") or ["CHECK"]
    if legal == ["STAY"]:
        return {"action": "STAY"}
    visible = obs.get("visible") or {}
    you = obs.get("you") or {}
    strength = _strength(obs)
    to_call = int(you.get("to_call") or 0)
    pot = max(1, int(visible.get("pot") or 1))
    raise_opt = _raise_option(legal)
    rand = rng.random() if rng is not None else 0.5

    if to_call == 0:
        if strength >= 0.55 and raise_opt:
            return {"action": raise_opt}
        # 明牌压制明显时也敢开火（对手明牌小而弃牌率高）
        if strength < 0.30 and raise_opt and rand < 0.22:
            return {"action": raise_opt}
        return {"action": _pick(legal, "CHECK", "CHECK")}

    price = to_call / (pot + to_call)
    equity = strength + (0.05 if strength > 0.5 else 0.0)
    if strength >= 0.80 and raise_opt:
        return {"action": raise_opt}
    if equity >= price + 0.03:
        if strength >= 0.64 and raise_opt and rand < 0.5:
            return {"action": raise_opt}
        return {"action": _pick(legal, "CALL", "CHECK")}
    if rand < 0.12 and raise_opt:
        return {"action": raise_opt}      # 少量反诈唬
    return {"action": _pick(legal, "FOLD", "CHECK")}
