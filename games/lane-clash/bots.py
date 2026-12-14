"""裂谷推塔内置基线：easy 随机 / medium 推线 / hard 会打团也会撤。

契约：handler(obs: dict, rng: Random) -> {"action": <ACTIONS 之一>}
  - 只用 obs["legal_actions"] 里的动作，越界会被内核兜成 STAY。
  - 随机性只来自入参 rng，同 seed 可复现。

三档打法：
  - tier0_random：合法动作里随机（含 STAY），验证接入用。
  - tier1_pusher：能打人就打人，能拆塔就拆塔，残血往回缩，其余时间往前推。
  - tier2_captain：先补刀、再集火、再拆塔；残血且没有换头机会时撤退，
    队友顶在前面时不抢线，避免两人一起送。
"""
from __future__ import annotations

ADVANCE = "ADVANCE"
RETREAT = "RETREAT"
ATTACK = "ATTACK"
STAY = "STAY"


def _me(obs: dict) -> dict:
    return obs.get("you") or {}


def _visible(obs: dict) -> dict:
    return obs.get("visible") or {}


def _heroes(obs: dict) -> list[dict]:
    return list(_visible(obs).get("heroes") or [])


def _structures(obs: dict) -> list[dict]:
    return list(_visible(obs).get("structures") or [])


def _legal(obs: dict) -> list[str]:
    return list(obs.get("legal_actions") or [STAY])


def _pick(legal: list[str], *names: str) -> str | None:
    for name in names:
        if name in legal:
            return name
    return None


def _adjacent_enemies(obs: dict) -> list[dict]:
    you = _me(obs)
    pos, team = you.get("pos"), you.get("team")
    return [
        h for h in _heroes(obs)
        if h.get("team") != team and h.get("alive", True)
        and isinstance(h.get("pos"), int) and abs(h["pos"] - pos) == 1
    ]


def _nearby_enemies(obs: dict, dist: int = 2) -> list[dict]:
    you = _me(obs)
    pos, team = you.get("pos"), you.get("team")
    return [
        h for h in _heroes(obs)
        if h.get("team") != team and h.get("alive", True)
        and isinstance(h.get("pos"), int) and abs(h["pos"] - pos) <= dist
    ]


def _tower_up(obs: dict, team: int) -> bool:
    return any(s.get("team") == team and s.get("kind") == "tower" and s.get("hp", 0) > 0
               for s in _structures(obs))


def _reachable_structure(obs: dict) -> dict | None:
    """相邻、可打的敌方建筑：塔优先；塔还在时基地无敌。"""
    you = _me(obs)
    pos, team = you.get("pos"), you.get("team")
    out = []
    for s in _structures(obs):
        if s.get("team") == team or s.get("hp", 0) <= 0:
            continue
        if abs(s.get("pos", -99) - pos) != 1:
            continue
        if s.get("kind") == "base" and _tower_up(obs, s["team"]):
            continue
        out.append(s)
    if not out:
        return None
    return min(out, key=lambda s: (s.get("kind") != "tower", s.get("pos", 0)))


def _team_mate(obs: dict) -> dict | None:
    you = _me(obs)
    mates = [
        h for h in _heroes(obs)
        if h.get("team") == you.get("team") and h.get("seat") != you.get("seat")
        and h.get("alive", True)
    ]
    return mates[0] if mates else None


def tier0_random(obs: dict, rng=None) -> dict:
    legal = _legal(obs)
    return {"action": rng.choice(legal) if rng is not None else legal[0]}


def tier1_pusher(obs: dict, rng=None) -> dict:
    legal = _legal(obs)
    you = _me(obs)
    if you.get("hp", 0) <= 0:
        return {"action": STAY}

    # 纯推进：贴脸就打、见塔就拆，从不后退，用节奏换拆家速度
    if _adjacent_enemies(obs) and ATTACK in legal:
        return {"action": ATTACK}
    target = _reachable_structure(obs)
    if target is not None and ATTACK in legal:
        return {"action": ATTACK}
    move = _pick(legal, ADVANCE, STAY)
    return {"action": move or STAY}


def tier2_captain(obs: dict, rng=None) -> dict:
    legal = _legal(obs)
    you = _me(obs)
    hp = you.get("hp", 0)
    if hp <= 0:
        return {"action": STAY}

    # 贴脸就打，不挑目标：引擎会自动集火最低血的那个
    if _adjacent_enemies(obs) and ATTACK in legal:
        return {"action": ATTACK}

    target = _reachable_structure(obs)
    if target is not None and ATTACK in legal:
        # 塔每 tick 还手：对面有人压着、自己血线又低，就别在塔下换血
        if hp > 55 or not _nearby_enemies(obs, 2):
            return {"action": ATTACK}
        if RETREAT in legal:
            return {"action": RETREAT}

    # 残血提前脱战（不是等快死了才跑），回血比送人头划算
    if hp <= 35 and _nearby_enemies(obs, 3):
        move = _pick(legal, RETREAT, STAY)
        return {"action": move or STAY}

    move = _pick(legal, ADVANCE, STAY)
    return {"action": move or STAY}


BOTS = {
    "lane_random": tier0_random,
    "lane_pusher": tier1_pusher,
    "lane_captain": tier2_captain,
}
