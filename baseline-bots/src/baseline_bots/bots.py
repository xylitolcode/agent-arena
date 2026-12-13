"""tier0~tier2 基线 Bot handler，签名 handler(obs: dict) -> {"action": str}。

obs 结构来自引擎 observe（见 engine/gridfood）：
  {tick, you:{seat,pos,score}, visible:{food:[[x,y]...], players:[{seat,pos,score}]}, legal_actions}
"""
from __future__ import annotations

import random

DELTA = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0), "STAY": (0, 0)}


def _pos(obs: dict) -> tuple[int, int]:
    return tuple(obs["you"]["pos"])


def _food(obs: dict) -> list[tuple[int, int]]:
    return [tuple(p) for p in obs["visible"].get("food", [])]


def _players(obs: dict) -> list[dict]:
    return obs["visible"].get("players", [])


def _new_pos(pos: tuple[int, int], action: str) -> tuple[int, int]:
    dx, dy = DELTA[action]
    return (pos[0] + dx, pos[1] + dy)


def _manh(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def tier0_random(obs: dict, rng=None) -> dict:
    """随机合法动作，验证接入不崩；rng 由 runner 按 seed 注入以保证可复现。"""
    choice = rng.choice if rng is not None else random.choice
    return {"action": choice(obs["legal_actions"])}


def tier1_rule(obs: dict, rng=None) -> dict:
    """贪心：朝最近豆子走，固定规则。"""
    pos = _pos(obs)
    food = _food(obs)
    best, best_d = None, 10**9
    for a in obs["legal_actions"]:
        np = _new_pos(pos, a)
        d = min((_manh(np, f) for f in food), default=0)
        if d < best_d:
            best_d, best = d, a
    return {"action": best}


def tier2_heuristic(obs: dict, rng=None) -> dict:
    """启发式：逼近最近豆为主，同时与对手保持距离避免卡位。"""
    pos = _pos(obs)
    food = _food(obs)
    me = obs["you"]["seat"]
    others = [p for p in _players(obs) if p["seat"] != me]
    best, best_score = None, -10**9
    for a in obs["legal_actions"]:
        np = _new_pos(pos, a)
        d_food = min((_manh(np, f) for f in food), default=0)
        d_opp = min((_manh(np, tuple(p["pos"])) for p in others), default=99)
        score = -d_food + 0.05 * d_opp
        if score > best_score:
            best_score, best = score, a
    return {"action": best}


BOTS = {
    "tier0_random": tier0_random,
    "tier1_rule": tier1_rule,
    "tier2_heuristic": tier2_heuristic,
}
