"""德州扑克内置基线 bot：随机 / 紧手 / 激进三档。

契约：handler(obs: dict, rng: Random) -> {"action": "<FOLD|CHECK|CALL|RAISE:xxx>"}
  - obs 来自内核 observe；非当前手 legal_actions 只有 "STAY"，原样返回即可。
  - 随机性只用入参 rng，保证同 seed 可复现。
  - 动作必须落在 legal_actions 内，否则内核兜底成 check/fold。

三档强度：
  - tier0_random：只做合法动作的随机挑，遇到下注用「跟一半弃一半」的粗规则。
  - tier1_tight：翻前按底牌强弱入池，翻后按成手牌型决定弃/跟/加，偏紧。
  - tier2_aggressive：算底池赔率（跟注额 / (池 + 跟注额)），强牌加注、弱牌按赔率抽诈唬。
"""
from __future__ import annotations

RANK_ORDER = "23456789TJQKA"

# 成手牌强度（0..8）转 0..1 的粗刻度，用于决策阈值
_HAND_STRENGTH = {
    "high_card": 0.10,
    "pair": 0.35,
    "two_pair": 0.55,
    "trips": 0.70,
    "straight": 0.80,
    "flush": 0.85,
    "full_house": 0.92,
    "quads": 0.97,
    "straight_flush": 1.0,
}


def _rank(ch: str) -> int:
    return RANK_ORDER.index(ch.upper()) + 2


def _preflop_strength(hole: list[str]) -> float:
    """底牌强度 0..1：对子 > 高张同花 > 连张，粗略但方向对。"""
    if len(hole) < 2:
        return 0.0
    r1, r2 = _rank(hole[0][0]), _rank(hole[1][0])
    s1, s2 = hole[0][1].lower(), hole[1][1].lower()
    hi, lo = max(r1, r2), min(r1, r2)
    suited = s1 == s2
    gap = hi - lo
    score = (hi - 2) / 12 * 0.55 + (lo - 2) / 12 * 0.2
    if r1 == r2:
        score += 0.35 + (hi - 2) / 12 * 0.15
    if suited:
        score += 0.06
    if gap == 1:
        score += 0.05
    elif gap == 2:
        score += 0.02
    elif gap >= 5:
        score -= 0.05
    return max(0.0, min(1.0, score))


def _pick(legal: list[str], want: str, fallback: str) -> str:
    return want if want in legal else (fallback if fallback in legal else legal[0])


def _raise_option(legal: list[str]) -> str | None:
    for token in ("RAISE:half", "RAISE:min", "RAISE:pot", "RAISE:allin"):
        if token in legal:
            return token
    return None


def _strength(obs: dict) -> float:
    you = obs.get("you") or {}
    visible = obs.get("visible") or {}
    if visible.get("board"):
        return _HAND_STRENGTH.get(you.get("made_hand", "high_card"), 0.2)
    return _preflop_strength(you.get("hole") or [])


def tier0_random(obs: dict, rng=None) -> dict:
    """随机：合法动作里挑，但面对大注时有一半概率弃牌（避免纯随机把钱送光）。"""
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
    """紧手：弱牌不恋战，强牌才加注。"""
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
        # 可以免费看牌：强牌下注，中等牌跟着过
        if strength >= 0.62 and raise_opt:
            return {"action": raise_opt}
        return {"action": _pick(legal, "CHECK", "CHECK")}

    price = to_call / (pot + to_call)
    if strength >= 0.72 and raise_opt:
        return {"action": raise_opt}
    if strength >= price + 0.12:
        return {"action": _pick(legal, "CALL", "CHECK")}
    if strength < 0.28 or price > 0.4:
        return {"action": _pick(legal, "FOLD", "CHECK")}
    return {"action": _pick(legal, "CALL", "CHECK")}


def tier2_aggressive(obs: dict, rng=None) -> dict:
    """激进：底池赔率 + 位置感，弱牌留一点诈唬频率。"""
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
        if strength < 0.30 and raise_opt and rand < 0.22:
            return {"action": raise_opt}          # 干燥牌面诈唬
        return {"action": _pick(legal, "CHECK", "CHECK")}

    price = to_call / (pot + to_call)
    equity = strength + (0.05 if strength > 0.5 else 0.0)
    if strength >= 0.8 and raise_opt:
        return {"action": raise_opt}
    if equity >= price + 0.02:
        if strength >= 0.62 and raise_opt and rand < 0.5:
            return {"action": raise_opt}
        return {"action": _pick(legal, "CALL", "CHECK")}
    if rand < 0.12 and raise_opt:
        return {"action": raise_opt}              # 少量反诈唬
    return {"action": _pick(legal, "FOLD", "CHECK")}
