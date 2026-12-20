"""真瓦西子日麻的内置机器人。

对外只暴露三个 handler：tier0_random / tier1_balanced / tier2_shanten，
平台按 manifest 的 handler 字段调用，入参 (obs, rng)，返回 {"action": "..."}。

机器人只看 observe() 的遮蔽帧，不碰引擎内部状态：
  - tier0：合法动作随机抽，能胡就胡，冒烟用；
  - tier1：精确向听 + 进张，鸣牌只在不掉向听时做；
  - tier2：牌效 + 立直判断 + 简单防守（对手立直后优先打现物）。
"""
from __future__ import annotations

import importlib.util
import os
import sys
from collections import Counter

_ENGINE = None


def _load_engine():
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine.py")
    name = "waxizi_riichi_engine"
    if name in sys.modules:
        _ENGINE = sys.modules[name]
        return _ENGINE
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    _ENGINE = mod
    return mod


def _you(obs):
    return obs.get("you") or {}


def _visible(obs):
    return obs.get("visible") or {}


def _legal(obs):
    return list(obs.get("legal_actions") or ["STAY"])


def _hand(obs):
    e = _load_engine()
    return [e.parse_tile(t) for t in (_you(obs).get("hand") or [])]


def _meld_count(obs):
    return len(_you(obs).get("melds") or [])


def _joker(obs):
    e = _load_engine()
    text = _visible(obs).get("joker") or ""
    return e.parse_tile(text) if text else None


def _shanten(hand, melds, jk):
    e = _load_engine()
    return e.shanten_counts(e._counts(hand), melds, jk)


def _waits(hand, melds, jk):
    e = _load_engine()
    return e.waiting_riichi(tuple(hand), melds, jk)


def _seen_counts(obs, seat):
    """自己视角已经见过的每种牌张数（手牌 + 所有牌河 + 明副露 + 宝牌指示）。"""
    e = _load_engine()
    seen = Counter(_hand(obs))
    for p in _visible(obs).get("players") or []:
        for text in p.get("discards") or []:
            seen[e.parse_tile(text)] += 1
        for meld in p.get("melds") or []:
            if meld.get("type") == "angang":
                continue
            for text in meld.get("tiles") or []:
                if text != "?":
                    seen[e.parse_tile(text)] += 1
    for text in _visible(obs).get("dora_indicators") or []:
        seen[e.parse_tile(text)] += 1
    return seen


def _dora_kinds(obs):
    e = _load_engine()
    return {e.parse_tile(t) for t in _visible(obs).get("dora_kinds") or []}


def _opponents_riichi(obs, seat):
    out = []
    for p in _visible(obs).get("players") or []:
        if p.get("seat") != seat and p.get("riichi"):
            out.append(p)
    return out


def _danger(kind, obs, seat):
    """现物优先：立直家牌河里有这张就安全。"""
    e = _load_engine()
    text = e.tile_str(kind)
    danger = 0
    for p in _opponents_riichi(obs, seat):
        river = set(p.get("discards") or [])
        danger += 0 if text in river else 2
    return danger


def _discard_candidates(obs):
    legal = _legal(obs)
    out = []
    for name in legal:
        if not name.startswith("DISCARD:"):
            continue
        raw = name.split(":", 1)[1]
        if raw.endswith(":OPAQUE"):
            raw = raw[:-7]
        out.append((name, _load_engine().parse_tile(raw)))
    return out


def _best_discard(obs, *, defend=False, value_dora=True):
    e = _load_engine()
    hand = _hand(obs)
    melds = _meld_count(obs)
    jk = _joker(obs)
    seat = _you(obs).get("seat", 0)
    dora = _dora_kinds(obs)
    seen = _seen_counts(obs, seat)
    threats = bool(_opponents_riichi(obs, seat)) if defend else False
    best = None
    best_key = None
    for name, kind in _discard_candidates(obs):
        rest = list(hand)
        if kind not in rest:
            continue
        rest.remove(kind)
        sh = _shanten(rest, melds, jk)
        waits = _waits(rest, melds, jk)
        ukeire = sum(max(0, 4 - seen.get(k, 0)) for k in waits)
        dora_pen = 3 if (value_dora and kind in dora) else 0
        danger = _danger(kind, obs, seat) if threats else 0
        key = (danger, sh, -ukeire, dora_pen, kind)
        if best_key is None or key < best_key:
            best_key = key
            best = name
    if best:
        return best
    for name in _legal(obs):
        if name.startswith("DISCARD:"):
            return name
    return None


def _riichi_option(obs):
    e = _load_engine()
    opts = [a for a in _legal(obs) if a.startswith("RIICHI:")]
    if not opts:
        return None
    hand = _hand(obs)
    melds = _meld_count(obs)
    jk = _joker(obs)
    seen = _seen_counts(obs, _you(obs).get("seat", 0))
    best = None
    best_key = None
    for name in opts:
        kind = e.parse_tile(name.split(":", 1)[1])
        rest = list(hand)
        if kind not in rest:
            continue
        rest.remove(kind)
        waits = _waits(rest, melds, jk)
        live = sum(max(0, 4 - seen.get(k, 0)) for k in waits)
        key = (-len(waits), -live, kind)
        if best_key is None or key < best_key:
            best_key = key
            best = name
    return best


def _shanten_after_claim(obs, name):
    e = _load_engine()
    hand = _hand(obs)
    melds = _meld_count(obs)
    jk = _joker(obs)
    kind_text = (_visible(obs).get("last_discard") or {}).get("tile") or ""
    kind = e.parse_tile(kind_text) if kind_text else None
    if kind is None:
        return 99
    if name.startswith("CHI:"):
        pair = e._parse_action_tiles(name.split(":", 1)[1])
        for k in pair:
            if k not in hand:
                return 99
            hand.remove(k)
        return _shanten(hand, melds + 1, jk)
    need = 3 if name.startswith("GANG") else 2
    if hand.count(kind) < need:
        return 99
    for _ in range(need):
        hand.remove(kind)
    return _shanten(hand, melds + 1, jk)


def _claim(obs, rng, *, smart=True):
    legal = _legal(obs)
    if "HU" in legal:
        return "HU"
    hand = _hand(obs)
    melds = _meld_count(obs)
    jk = _joker(obs)
    now = _shanten(hand, melds, jk)
    best = None
    best_sh = now
    for name in legal:
        if name in ("PASS", "STAY"):
            continue
        if name.startswith("PENG") or name.startswith("GANG") or name.startswith("CHI:"):
            sh = _shanten_after_claim(obs, name)
            if sh < best_sh:
                best_sh = sh
                best = name
    if best is not None:
        return best
    return "PASS" if "PASS" in legal else "STAY"


def tier0_random(obs, rng):
    """随机合法动作，能胡就胡；本盘结算后先准备下一盘。"""
    legal = _legal(obs)
    if "READY" in legal:
        return {"action": "READY"}
    if "HU" in legal:
        return {"action": "HU"}
    pool = [a for a in legal if a != "STAY"]
    if not pool:
        return {"action": "STAY"}
    return {"action": pool[rng.randrange(len(pool))]}


def tier1_balanced(obs, rng):
    """精确向听 + 进张，不刻意防守。"""
    legal = _legal(obs)
    if "READY" in legal:
        return {"action": "READY"}
    if "PASS" in legal:
        return {"action": _claim(obs, rng, smart=False)}
    if "HU" in legal:
        return {"action": "HU"}
    riichi = _riichi_option(obs)
    if riichi and _you(obs).get("score", 0) >= 1000:
        return {"action": riichi}
    name = _best_discard(obs, defend=False)
    return {"action": name or "STAY"}


def tier2_shanten(obs, rng):
    """牌效 + 立直判断 + 简单防守。"""
    legal = _legal(obs)
    if "READY" in legal:
        return {"action": "READY"}
    if "PASS" in legal:
        return {"action": _claim(obs, rng, smart=True)}
    if "HU" in legal:
        return {"action": "HU"}
    if "KYUUSHU" in legal:
        hand = _hand(obs)
        if _shanten(hand, _meld_count(obs), _joker(obs)) >= 4:
            return {"action": "KYUUSHU"}
    riichi = _riichi_option(obs)
    if riichi and _you(obs).get("score", 0) >= 1000:
        return {"action": riichi}
    for name in legal:
        if name.startswith("BUGANG:"):
            return {"action": name}
    name = _best_discard(obs, defend=True)
    return {"action": name or "STAY"}
