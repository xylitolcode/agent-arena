"""双王共治 tier0~tier2 基线 Bot：signature handler(obs: dict, rng=None) -> {"action": str}。

obs 来自引擎 observe：
  {tick, you:{seat, role, side, hand[{id,card}], chars[{id,name}], plays_left, finished},
   visible:{court, phase, to_act, tracks, debt, hands, table, event, flags, events, over, outcome},
   legal_actions}

三个档位：
  tk_random   随机合法动作（验证接入不崩）
  tk_steward  守成派：两座用同一套公开规则投票（不会互相僵持）；先对牌，余钱还债，卡手才折算
  tk_regent   摄政派：投票会躲阈值；会预留金币；到期前用人物牌/折算兜底
"""
from __future__ import annotations

import random

TRACK_WEIGHTS = {"民心": 1.0, "军心": 1.0, "国库": 1.0, "圣眷": 0.5, "王意": -1.0}


def _pick(legal: list[str]) -> str:
    return legal[0] if legal else "STAY"


def tk_random(obs: dict, rng=None) -> dict:
    """随机合法动作：验证接入不崩。rng 由 runner 按 seed 注入，保证可复现。"""
    legal = obs["legal_actions"]
    choice = rng.choice if rng is not None else random.choice
    return {"action": choice(legal)}


def _vote_choice(obs: dict, aware: bool) -> str:
    """两座共用的确定性投票规则：只看公开信息，所以同档位两座会投出同一票。"""
    legal = [a for a in obs["legal_actions"] if a.startswith("VOTE:")]
    if not legal:
        return _pick(obs["legal_actions"])
    vis = obs["visible"]
    ev = vis.get("event") or {}
    opts = {o["key"]: o for o in ev.get("options", [])}
    tracks = vis["tracks"]
    debt = vis["debt"]
    scored: list[tuple[float, str]] = []
    for act in legal:
        key = act.split(":", 1)[1]
        o = opts.get(key)
        if not o:
            continue
        # 只考虑「两座都能投」的选项，避免自己把自己投进僵持
        if o.get("available") != [True, True]:
            continue
        score = 0.0
        for name, dv in (o.get("tracks") or {}).items():
            cur = tracks[name]
            new = max(0, min(10, cur + dv))
            score += TRACK_WEIGHTS.get(name, 1.0) * (new - cur)
            # 两档都会躲阈值：靠近崩盘线/处刑线的变化要重罚
            if name in ("民心", "军心", "国库") and new <= 2:
                score -= 3.0 * (3 - new)
            if name == "圣眷" and (new <= 2 or new >= 8):
                score -= 2.5
            if name == "军心" and aware and new >= 8:
                score -= 1.5
            if name == "王意" and new >= 7:
                score -= 2.0 * (new - 6)
        if o.get("debt"):
            new_debt = max(0, debt + o["debt"])
            score += -(0.3 if aware else 0.2) * (new_debt - debt)
        if o.get("flag"):
            score += 1.2 if aware else 0.6
        if o.get("char"):
            score += 1.0 if aware else 0.6
        scored.append((score, act))
    if not scored:
        return legal[0]
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored[0][1]


def _play_choice(obs: dict, hard: bool) -> str:
    legal = obs["legal_actions"]
    you = obs["you"]
    vis = obs["visible"]
    side = you["side"]
    table = vis["table"]
    by_eid = {e["id"]: e for e in table}
    hand = you["hand"]
    debt = vis["debt"]
    court = vis["court"]

    plays = [a for a in legal if a.startswith("PLAY:")]
    chars = [a for a in legal if a.startswith("CHAR:")]
    folds = [a for a in legal if a.startswith("FOLD:")]
    pays = [a for a in legal if a.startswith("PAY:")]

    gold_ids = [c["id"] for c in hand if c["card"] == "金币"]
    gold_need = 0
    if side == "inner":
        for e in table:
            gold_need += sum(1 for s in e["slots"]["inner"]
                             if not s["filled"] and s["label"] == "金币")

    # 1) 余钱先还债（还债不占出牌次数；金币超出王命需求才拿去还，且留一张金币底）
    if pays and gold_ids:
        if hard:
            reserve = gold_need + (1 if (debt > 4 and court < 30) else 0)
        else:
            reserve = gold_need + (1 if (debt > 0 and court < 28) else 0)
        if len(gold_ids) > reserve:
            return f"PAY:{gold_ids[0]}"

    # 2) 人物牌：摄政派看到「人物牌能直接喂饱临期王命」就先打
    def char_key(a: str):
        _, _ch, eid = a.split(":", 2)
        e = by_eid[eid]
        return (0 if e["days_left"] <= 2 else 1, e["days_left"], e["due"], eid)

    if chars:
        best_char = min(chars, key=char_key)
        e = by_eid[best_char.split(":", 2)[2]]
        my_left = e["inner_left"] if side == "inner" else e["outer_left"]
        other_left = e["outer_left"] if side == "inner" else e["inner_left"]
        instant_finish = my_left >= 2 and other_left == 0
        if not plays and e["days_left"] <= 2:
            return best_char
        if hard and instant_finish and e["days_left"] <= 3:
            return best_char

    # 3) 对牌：优先能直接喂饱的王命，其次最临期的
    if plays:
        def play_key(a: str):
            _, uid, eid = a.split(":", 2)
            e = by_eid[eid]
            left_all = e["inner_left"] + e["outer_left"]
            return (0 if left_all == 1 else 1, e["days_left"], e["due"], eid, uid)

        return min(plays, key=play_key)

    # 4) 折算：只在不折算就要逾期时用；尽量丢「当前用不上的牌」，别把金币折进去
    if folds:
        urgent = [e for e in table
                  if (e["inner_left"] if side == "inner" else e["outer_left"]) > 0
                  and e["days_left"] <= 2]
        if urgent:
            target = min(urgent, key=lambda e: (e["days_left"], e["due"], e["id"]))
            useful = set()
            for e in table:
                for s in e["slots"][side]:
                    if not s["filled"]:
                        useful.add(s["label"])
            label_of = {c["id"]: c["card"] for c in hand}
            cands = [a for a in folds if a.split(":", 2)[2] == target["id"]]

            def fold_key(a: str):
                pair = a.split(":", 2)[1].split(",")
                score = 0
                for u in pair:
                    lab = label_of.get(u, "")
                    if lab in useful:
                        score += 2
                    if lab == "金币" and gold_need > 0:
                        score += 1
                return (score, a)

            return min(cands, key=fold_key)

    return "END"


def tk_steward(obs: dict, rng=None) -> dict:
    """守成派：同一套公开规则投票；先对牌→余钱还债→临期折算→END。"""
    legal = obs["legal_actions"]
    if not legal:
        return {"action": "STAY"}
    if legal[0].startswith("VOTE:"):
        return {"action": _vote_choice(obs, aware=False)}
    if obs["visible"]["phase"] == "play" and obs["visible"].get("to_act") == obs["you"]["seat"]:
        return {"action": _play_choice(obs, hard=False)}
    return {"action": legal[0]}


def tk_regent(obs: dict, rng=None) -> dict:
    """摄政派：投票会躲阈值；会留一张金币底；人物牌（临期直喂）与折算兜底都用上。"""
    legal = obs["legal_actions"]
    if not legal:
        return {"action": "STAY"}
    if legal[0].startswith("VOTE:"):
        return {"action": _vote_choice(obs, aware=True)}
    if obs["visible"]["phase"] == "play" and obs["visible"].get("to_act") == obs["you"]["seat"]:
        return {"action": _play_choice(obs, hard=True)}
    return {"action": legal[0]}


BOTS = {
    "tk_random": tk_random,
    "tk_steward": tk_steward,
    "tk_regent": tk_regent,
}