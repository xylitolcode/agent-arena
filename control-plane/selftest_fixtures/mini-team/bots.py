"""自检夹具 mini-team 的内置基线：合法动作固定/随机。"""
from __future__ import annotations


def advance(obs: dict, rng=None) -> dict:
    return {"action": "ADVANCE"}


def attack(obs: dict, rng=None) -> dict:
    return {"action": "ATTACK"}


def random_act(obs: dict, rng=None) -> dict:
    legal = obs.get("legal_actions") or ["STAY"]
    return {"action": rng.choice(legal) if rng is not None else legal[0]}