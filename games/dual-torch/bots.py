"""双炬 tier0~tier2 基线 Bot：signature handler(obs: dict, rng=None) -> {"action": str}。

obs 来自引擎 observe：
  {tick, you:{seat,pos,hp,alive}, visible:{size, heroes, beacons, monsters, rocks, events}, legal_actions}
"""
from __future__ import annotations

import random

DIRS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}


def _manh(a, b) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _step_pos(pos, action: str):
    dx, dy = DIRS[action.split(":", 1)[1]]
    return (pos[0] + dx, pos[1] + dy)


def _other(obs: dict) -> dict:
    seat = obs["you"]["seat"]
    return next(h for h in obs["visible"]["heroes"] if h["seat"] != seat)


def _idle(obs: dict) -> dict:
    legal = obs["legal_actions"]
    return {"action": "WAIT" if "WAIT" in legal else legal[0]}


def tier0_random(obs: dict, rng=None) -> dict:
    """随机合法动作：验证接入不崩。rng 由 runner 按 seed 注入，保证可复现。"""
    if not obs["you"].get("alive", True):
        return _idle(obs)
    choice = rng.choice if rng is not None else random.choice
    return {"action": choice(obs["legal_actions"])}


def tier1_guardian(obs: dict, rng=None) -> dict:
    """守灯：贴脸就打（优先合击目标），站在灯塔上就点，没怪就走向最近的暗灯塔。"""
    if not obs["you"].get("alive", True):
        return _idle(obs)
    legal = obs["legal_actions"]
    me = obs["you"]
    my_pos = tuple(me["pos"])
    mate = _other(obs)
    by_id = {m["id"]: m for m in obs["visible"]["monsters"]}
    attacks = [a for a in legal if a.startswith("ATTACK:")]
    if attacks:
        def akey(a: str):
            m = by_id[a.split(":", 1)[1]]
            mate_adj = _manh(m["pos"], mate["pos"]) == 1
            return (0 if mate_adj else 1, m["hp"], m["id"])
        return {"action": min(attacks, key=akey)}
    if "LIGHT" in legal:
        return {"action": "LIGHT"}
    unlit = [b for b in obs["visible"]["beacons"] if not b["lit"]]
    moves = [a for a in legal if a.startswith("MOVE:")]
    if unlit and moves:
        def mkey(a: str):
            np = _step_pos(my_pos, a)
            return (min(_manh(np, b["pos"]) for b in unlit), a)
        return {"action": min(moves, key=mkey)}
    if "GUARD" in legal and mate["alive"] and _manh(my_pos, mate["pos"]) == 1:
        return {"action": "GUARD"}
    return _idle(obs)


def tier2_tactician(obs: dict, rng=None) -> dict:
    """战术：队友残血贴脸时去合击/挡刀；平时贴脸打合击目标，站灯就点，走向最近暗灯塔。"""
    if not obs["you"].get("alive", True):
        return _idle(obs)
    legal = obs["legal_actions"]
    me = obs["you"]
    my_pos = tuple(me["pos"])
    vis = obs["visible"]
    mate = _other(obs)
    by_id = {m["id"]: m for m in vis["monsters"]}
    attacks = [a for a in legal if a.startswith("ATTACK:")]
    moves = [a for a in legal if a.startswith("MOVE:")]
    unlit = [b for b in vis["beacons"] if not b["lit"]]
    mate_threats = (
        [m for m in vis["monsters"] if _manh(m["pos"], mate["pos"]) == 1]
        if mate["alive"] else []
    )

    def best_move(goal) -> str | None:
        if not moves:
            return None

        def key(a: str):
            np = _step_pos(my_pos, a)
            return (_manh(np, goal), a)
        return min(moves, key=key)

    # 1) 队友残血被贴脸：能打就打（下一手还能合击），够不着就贴过去或就地挡刀
    if mate["alive"] and mate["hp"] == 1 and mate_threats:
        if attacks:
            return {"action": min(
                attacks, key=lambda a: (by_id[a.split(":", 1)[1]]["hp"], a)
            )}
        if "GUARD" in legal and _manh(my_pos, mate["pos"]) == 1:
            return {"action": "GUARD"}
        m0 = min(mate_threats, key=lambda m: (_manh(my_pos, m["pos"]), m["id"]))
        act = best_move(m0["pos"])
        if act:
            return {"action": act}

    # 2) 贴脸有怪：打；优先和队友相邻的那只（合击），其次血少的
    if attacks:
        def akey(a: str):
            m = by_id[a.split(":", 1)[1]]
            combo = mate["alive"] and _manh(m["pos"], mate["pos"]) == 1
            return (0 if combo else 1, m["hp"], m["id"])
        return {"action": min(attacks, key=akey)}

    # 3) 站在暗灯塔上且没怪贴脸：点灯（点灯的动静会引怪，队友得留神）
    if "LIGHT" in legal:
        return {"action": "LIGHT"}

    # 4) 队友残血且在灯塔附近被怪围着：先靠过去威胁那只怪（下回合合击），别自己闷头点别的灯
    if mate["alive"] and mate_threats and mate["hp"] <= 2:
        m0 = min(mate_threats, key=lambda m: (_manh(my_pos, m["pos"]), m["id"]))
        if moves:
            def mkey(a: str):
                np = _step_pos(my_pos, a)
                return (_manh(np, m0["pos"]), _manh(np, mate["pos"]), a)
            return {"action": min(moves, key=mkey)}

    # 5) 走向最近的一座暗灯塔
    if unlit:
        if moves:
            def ukey(a: str):
                np = _step_pos(my_pos, a)
                return (min(_manh(np, b["pos"]) for b in unlit), a)
            return {"action": min(moves, key=ukey)}
        if "WAIT" in legal:
            return {"action": "WAIT"}

    # 6) 没灯可点了：贴队友待机
    if "GUARD" in legal and mate["alive"] and _manh(my_pos, mate["pos"]) == 1:
        return {"action": "GUARD"}
    return _idle(obs)


BOTS = {
    "dt_random": tier0_random,
    "dt_guardian": tier1_guardian,
    "dt_tactician": tier2_tactician,
}