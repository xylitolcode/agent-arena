"""广东麻将（推倒胡 + 红中赖子）内置 bot：三档，契约 handler(obs, rng) -> {"action": 动作名}。

这一版不是「打孤张」的占位实现，而是按真实牌效在打：

1. **精确向听**：直接用引擎的 `shanten_counts`（按门枚举拆解 + DP 合成，
   赖子按「可变任意牌」递归求解），沙盘显示的向听和 bot 判断的是同一个数。
2. **进张（ukeire）**：按公开信息（自己的手牌、四家的牌河、四家的副露）算出
   每张牌的剩余张数，统计「摸到哪几张能降向听」，加权求和后比较不同打牌。
3. **听牌看番**：已经听牌时枚举全部和牌张，用引擎的 WinContext/fan_of 算真实番数，
   按「剩余张数 × 该张和牌分」求期望 —— 但番只当平手仲裁：实测为了番去听窄牌，
   赢率掉得比番数涨得快。
4. **鸣牌**：碰的前提是「碰完打一张能少一向听」；门清正做七对/清一色时不碰。
   暗杠/补杠默认做，会破清一色才收手。
5. **防守**：牌墙进 26 张以内才开始算威胁（副露数 + 牌河长度），
   现物最安全、中张最危险、两面筋次之；自己听牌就硬推。

三档：
  tier0_random   随机合法动作，能胡就胡 —— 冒烟用。
  tier1_balanced 精确向听 + 进张，不防守、不算番 —— 稳但不狠。
  tier2_shanten  上面全部：牌效 + 鸣牌核算 + 听牌看番 + 残局防守 —— 会打的那种。
"""
from __future__ import annotations

import importlib.util
import os
import sys


def _load_engine():
    """按文件路径装载同目录 engine.py（插件装载器按文件加载，没有包上下文）。"""
    name = "_arena_mj_engine_for_bots"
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

KIND_COUNT = E.KIND_COUNT
COPIES = E.COPIES
HONOR_START = 27
JOKER_KIND = E.JOKER_KIND
parse_tile = E.parse_tile
tile_str = E.tile_str
is_winning = E.is_winning
waiting_tiles = E.waiting_tiles
fan_of = E.fan_of
score_of = E.score_of
MELD_PENG = E.MELD_PENG
MELD_ANGANG = E.MELD_ANGANG
DORA_POINT = E.DORA_POINT

# 凑桌 bot：点炮/抢杠时按此概率放掉、不轻易胡（0=见胡必胡，1=从不点炮胡；自摸照胡）。
# 想让内置对手更"温和"就调高，想恢复凶狠就设 0。
HU_PASS_PROB = 0.5


# ---------------------------------------------------------------- 观测读取

def _you(obs):
    return obs.get("you") or {}


def _visible(obs):
    return obs.get("visible") or {}


def _hand_flags(obs):
    """与自己手牌一一对应的玻璃标记；老观察帧没有就默认全玻璃。"""
    flags = _you(obs).get("hand_transparent")
    if isinstance(flags, list) and len(flags) == len(_hand(obs)):
        return [bool(t) for t in flags]
    return [True] * len(_hand(obs))


def _hand(obs):
    return [t for t in (_you(obs).get("hand") or [])]


def _melds(obs):
    return list(_you(obs).get("melds") or [])


def _legal(obs):
    return list(obs.get("legal_actions") or ["STAY"])


def _discard_names(obs):
    return [a for a in _legal(obs) if a.startswith("DISCARD:")]


def _joker_kind(obs):
    """从观测里取赖子牌种；空串表示本局关掉赖子。"""
    text = _you(obs).get("joker") or ""
    if not text:
        return None
    try:
        return parse_tile(text)
    except ValueError:
        return None


def _dora_set(obs):
    """本局宝牌牌种集合（从 visible.dora_kinds 解析）；未开宝牌返回空集。"""
    ks = _visible(obs).get("dora_kinds")
    if not isinstance(ks, list):
        return frozenset()
    out = set()
    for t in ks:
        try:
            out.add(parse_tile(t))
        except (ValueError, TypeError):
            pass
    return frozenset(out)


def _is_joker_discard(name, jk):
    """这个动作是不是「打赖子」。"""
    if jk is None or not isinstance(name, str) or not name.startswith("DISCARD:"):
        return False
    raw = name.split(":", 1)[1]
    if raw.endswith(":OPAQUE"):
        raw = raw[:-len(":OPAQUE")]
    try:
        return parse_tile(raw) == jk
    except ValueError:
        return False


def _fan_cap(obs):
    try:
        return int(_visible(obs).get("fan_cap") or E.DEFAULT_FAN_CAP)
    except (TypeError, ValueError):
        return E.DEFAULT_FAN_CAP


def _winds(obs):
    """(自己的门风序号, 圈风序号)，0 东 / 1 南 / 2 西 / 3 北；字段缺失回落东。"""
    names = E.WIND_NAMES
    you = _you(obs)
    sw = you.get("wind")
    if not sw:
        seat = you.get("seat") or 0
        for p in _visible(obs).get("players") or []:
            if p.get("seat") == seat:
                sw = p.get("wind")
                break
    rw = _visible(obs).get("round_wind")
    return (names.index(sw) if sw in names else 0,
            names.index(rw) if rw in names else 0)


def _counts(texts):
    counts = [0] * KIND_COUNT
    for t in texts:
        try:
            counts[parse_tile(t)] += 1
        except ValueError:
            continue
    return counts


def _tiles_of(counts):
    out = []
    for k, n in enumerate(counts):
        out.extend([k] * n)
    return out


def _meld_groups(obs):
    """自己副露的牌组（牌面 kind）与类型，喂给 WinContext 算番。"""
    groups, types = [], []
    for md in _melds(obs):
        kinds = []
        for t in md.get("tiles") or []:
            try:
                kinds.append(parse_tile(t))
            except ValueError:
                pass
        if kinds:
            groups.append(tuple(kinds))
            types.append(md.get("type") or MELD_PENG)
    return tuple(groups), tuple(types)


# ---------------------------------------------------------------- 1) 向听

# 向听直接复用引擎那一份（引擎里是精确实现，沙盘显示和 bot 决策用同一套）
shanten = E.shanten_counts


# ---------------------------------------------------------------- 2) 进张 / 残张

def _remaining(obs):
    """每种牌还剩几张没露面（自己的手牌 + 所有牌河 + 所有副露都算露面）。"""
    seen = _counts(_hand(obs))
    for p in _visible(obs).get("players") or []:
        # 瓦西子：对手手里的玻璃牌是公开情报，必须从「未知张」里扣掉
        for text, n in (p.get("open_counts") or {}).items():
            try:
                seen[parse_tile(text)] += int(n)
            except ValueError:
                pass
        for t in p.get("discards") or []:
            try:
                seen[parse_tile(t)] += 1
            except ValueError:
                pass
        for md in p.get("melds") or []:
            for t in md.get("tiles") or []:
                try:
                    seen[parse_tile(t)] += 1
                except ValueError:
                    pass
    return [max(0, COPIES - n) for n in seen]


def _ukeire(counts, melds, jk, remain, base):
    """摸到哪几张能降向听：返回 (总进张数, 具体牌种)。"""
    total = 0
    kinds = []
    for k in range(KIND_COUNT):
        if remain[k] <= 0 or counts[k] >= COPIES:
            continue
        c = list(counts)
        c[k] += 1
        if shanten(tuple(c), melds, jk) < base:
            total += remain[k]
            kinds.append(k)
    return total, kinds


# ---------------------------------------------------------------- 3) 听牌期望（算番）

def _win_points(counts, melds_groups, meld_types, joker, cap, winds=(0, 0), dora=frozenset()):
    """这一手（14 张）和牌的期望分：自摸三家付、点炮一家付，所以自摸那条按 3 倍算。
    宝牌每张 +DORA_POINT，引擎口径是「三家各付」，故宝牌贡献恒为 3×dora_pts。"""
    tiles = _tiles_of(counts)
    seat_wind, round_wind = winds
    ctx_r = E.WinContext(tuple(tiles), melds_groups, meld_types, joker_kind=joker,
                         seat_wind=seat_wind, round_wind=round_wind)
    _n1, fan_r = fan_of(ctx_r, cap)
    pts_r = score_of(fan_r, cap)
    ctx_z = E.WinContext(tuple(tiles), melds_groups, meld_types, joker_kind=joker, zimo=True,
                         seat_wind=seat_wind, round_wind=round_wind)
    _n2, fan_z = fan_of(ctx_z, cap)
    pts_z = score_of(fan_z, cap)
    dora_cnt = sum(1 for t in tiles if t in dora) + sum(1 for g in melds_groups for t in g if t in dora)
    dora_gain = 3.0 * dora_cnt * DORA_POINT
    # 摸到这张牌后，约 45% 是自己摸到（三家付），55% 是别人打出（一家付）
    return 0.45 * 3.0 * pts_z + 0.55 * pts_r + dora_gain, max(fan_r, fan_z)


def _wait_value(counts13, melds, melds_groups, meld_types, joker, cap, remain, winds=(0, 0),
                dora=frozenset()):
    """13 张听牌状态的期望：Σ 剩余张数 × 该张的和牌分，附带最大番。"""
    tiles = _tiles_of(counts13)
    exp = 0.0
    kinds = 0
    best_fan = 0
    for k in range(KIND_COUNT):
        if remain[k] <= 0 or counts13[k] >= COPIES:
            continue
        if not is_winning(tuple(tiles) + (k,), melds, joker):
            continue
        c = list(counts13)
        c[k] += 1
        pts, fan = _win_points(c, melds_groups, meld_types, joker, cap, winds, dora)
        exp += remain[k] * pts
        kinds += remain[k]
        best_fan = max(best_fan, fan)
    return exp, kinds, best_fan


# ---------------------------------------------------------------- 4) 防守

def _threats(obs, seat):
    """各家对我的威胁度（只看公开信息）：副露越多、牌河越长越像听牌。

    牌墙还厚的时候大家都在抢速度，谁也没到听牌的份上，这时候躲是白躲；
    进入残局（牌墙 26 张以内）才认真算账。
    """
    if int((_visible(obs).get("wall_left") or 99)) > 26:
        return {}
    out = {}
    for p in _visible(obs).get("players") or []:
        s = p.get("seat")
        if s is None or s == seat:
            continue
        melds = len(p.get("melds") or [])
        disc = len(p.get("discards") or [])
        threat = 0
        if melds >= 4:
            threat = 4
        elif melds == 3:
            threat = 3
        elif melds == 2:
            threat = 2
        elif melds == 1:
            threat = 1
        if disc >= 8:
            threat += 1
        if disc >= 12:
            threat += 1
        # 暗牌越多，手牌越难读，按「未知威胁」加分
        opaque = int(p.get("opaque_count") or 0)
        if opaque >= 3:
            threat += 1
        elif opaque >= 1 and melds >= 1:
            threat += 1
        if threat < 2:                 # 看不出听牌就不躲
            threat = 0
        out[s] = min(4, threat)
    return out


def _danger(kind, obs, seat, threats):
    """打这张的危险度 0..4：现物最安全，中张最危险，字牌看残张。"""
    worst = 0
    for p in _visible(obs).get("players") or []:
        s = p.get("seat")
        if s is None or s == seat:
            continue
        threat = threats.get(s, 0)
        if threat <= 0:
            continue
        discards = set()
        for t in p.get("discards") or []:
            try:
                discards.add(parse_tile(t))
            except ValueError:
                pass
        if kind in discards:              # 现物
            d = 0
        elif kind >= HONOR_START:         # 字牌：越到后面越安全
            d = 2
        else:
            base = kind - kind % 9
            rel = kind - base
            d = 3 if 2 <= rel <= 6 else 2
            left = kind - 3
            right = kind + 3
            suji = 0
            if 0 <= left - base < 9 and left in discards:
                suji += 1
            if 0 <= right - base < 9 and right in discards:
                suji += 1
            if suji >= 2:
                d -= 2
            elif suji == 1:
                d -= 1
            if d < 0:
                d = 0
        worst = max(worst, d * threat)
    return worst


def _safety_weight(shanten_now):
    """自己越远越该收手；听牌就硬推。只对「像听牌」的对手才认真躲。"""
    if shanten_now <= 1:
        return 0
    if shanten_now == 2:
        return 25
    if shanten_now == 3:
        return 70
    return 130


# ---------------------------------------------------------------- 5) 出牌

def _evaluate_discards(obs, *, fan_aware=True, defend=True):
    """给每个合法打牌打分，返回 [(分数, 牌面字符串)]，按分数降序。"""
    hand = _hand(obs)
    if not hand:
        return []
    seat = _you(obs).get("seat") or 0
    melds_n = len(_melds(obs))
    meld_groups, meld_types = _meld_groups(obs)
    jk = _joker_kind(obs)
    cap = _fan_cap(obs)
    counts = _counts(hand)
    jokers = counts[jk] if jk is not None else 0
    remain = _remaining(obs)
    threats = _threats(obs, seat) if defend else {}
    cur = shanten(counts, melds_n, jk)
    weight = _safety_weight(cur) if defend else 0
    winds = _winds(obs)
    dora = _dora_set(obs)

    # 第一趟：只算向听（便宜），把候选按向听分档
    rows = []
    seen = set()
    flags = _hand_flags(obs)
    opaque_by_kind = [0] * KIND_COUNT
    glass_by_kind = [0] * KIND_COUNT
    for t, tflag in zip(hand, flags):
        try:
            k = parse_tile(t)
        except ValueError:
            continue
        if tflag:
            glass_by_kind[k] += 1
        else:
            opaque_by_kind[k] += 1
    names = _discard_names(obs)
    has_non_joker = True
    if jk is not None:
        has_non_joker = any(not _is_joker_discard(n, jk) for n in names)
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        raw = name.split(":", 1)[1]
        opaque_action = raw.endswith(":OPAQUE")
        if opaque_action:
            raw = raw[:-len(":OPAQUE")]
        text = raw
        kind = parse_tile(text)
        if jk is not None and kind == jk and has_non_joker:
            continue                          # 有非赖子可打就绝不打赖子
        rest = list(counts)
        rest[kind] -= 1
        rest = tuple(rest)
        sh = shanten(rest, melds_n, jk)
        danger = _danger(kind, obs, seat, threats) if (defend and weight) else 0
        score = sh * -100_000 - danger * weight
        # 同向听时优先打玻璃牌、把暗牌留在手里当底牌；显式打暗牌要扣分
        if opaque_action:
            score -= 150
        elif glass_by_kind[kind] > 0 and opaque_by_kind[kind] > 0:
            score += 120
        if dora and kind in dora:
            score -= 8_000                        # 宝牌尽量留手里赚分，除非同向听下别无可打
        if jk is not None and kind == jk:
            score -= 200_000                     # 赖子当万能牌，几乎永远不打
        # 同分时先丢字牌、再丢边张，别把中间的搭子拆了
        score -= 0.1 * (0 if kind >= HONOR_START else kind % 9)
        rows.append([score, name, kind, rest, sh])

    if not rows:
        return []
    # 第二趟：只给最好那一档算进张/听牌期望（贵）
    best_sh = min(r[4] for r in rows)
    for row in rows:
        score, text, kind, rest, sh = row
        if sh > best_sh:
            row[0] = score - 1_000_000 * (sh - best_sh)
            continue
        if sh <= 0:
            # 听牌：先看还有几张能摸（进张），再看番——番只当平手时的仲裁，
            # 实测为了番去听一张窄牌，赢率掉得比番数涨得快。
            waits = waiting_tiles(_tiles_of(rest), melds_n, jk)
            wait_n = sum(remain[k] for k in waits)
            exp = 0.0
            best_fan = 0
            if fan_aware:
                exp, wait_n, best_fan = _wait_value(rest, melds_n, meld_groups, meld_types,
                                                    jk, cap, remain, winds, dora)
            row[0] = score + 5_000_000 + wait_n * 100 + exp * 0.6 + best_fan * 20
        else:
            uk, _kinds = _ukeire(rest, melds_n, jk, remain, sh)
            row[0] = score + uk * (90 if sh == 1 else 32) + (1_500 if sh == 1 else 0)

    rows.sort(key=lambda r: -r[0])
    return [(r[0], r[1]) for r in rows]


def _best_discard(obs, *, fan_aware=True, defend=True):
    scored = _evaluate_discards(obs, fan_aware=fan_aware, defend=defend)
    if not scored:
        return None
    return scored[0][1]


# ---------------------------------------------------------------- 7) 鸣牌

def _best_after_discard_shanten(rest_counts, melds_n, jk):
    """11 张 + 1 副新副露：打出最好的一张之后的向听。"""
    best = 99
    for k in range(KIND_COUNT):
        if not rest_counts[k]:
            continue
        c = list(rest_counts)
        c[k] -= 1
        sh = shanten(tuple(c), melds_n, jk)
        if sh < best:
            best = sh
    return best


def _should_peng(obs):
    """碰不碰：碰完能少一向听就碰（这是能吃进张的唯一方式，实测赢率明显更高）。

    例外是「碰了会把手里的大牌毁掉」：门清七对、门清清一色、以及碰完会掉向听。
    """
    legal = _legal(obs)
    if "PENG" not in legal:
        return False
    last = _visible(obs).get("last_discard") or {}
    text = last.get("tile") or ""
    if not text:
        return False
    kind = parse_tile(text)
    hand = _counts(_hand(obs))
    melds_n = len(_melds(obs))
    jk = _joker_kind(obs)
    jokers = hand[jk] if jk is not None else 0

    # 门清正在做七对/清一色，碰一下就废了
    pairs = sum(1 for n in hand if n >= 2)
    suits = [sum(hand[s * 9: s * 9 + 9]) for s in range(3)]
    honors = sum(hand[HONOR_START:]) - jokers
    if melds_n == 0:
        if pairs >= 6:
            return False
        if max(suits) >= 10 and honors == 0 and kind // 9 != suits.index(max(suits)):
            return False

    rest = list(hand)
    rest[kind] -= 2
    rest = tuple(rest)
    after = _best_after_discard_shanten(rest, melds_n + 1, jk)
    now = shanten(tuple(hand), melds_n, jk)
    return after < now


def _should_gang_turn(obs, name):
    """自己回合的暗杠/补杠：门清暗杠白赚，破了清一色才不杠。"""
    kind = parse_tile(name.split(":", 1)[1])
    if name.startswith("GANG:") and kind == _joker_kind(obs):
        return False
    counts = _counts(_hand(obs))
    suits = [sum(counts[s * 9: s * 9 + 9]) for s in range(3)]
    honors = sum(counts[HONOR_START:])
    if max(suits) >= 10 and honors == 0 and kind // 9 != suits.index(max(suits)):
        return False
    return True


def _claim(obs, rng, *, smart=True):
    """应答态总决策：胡 > 杠 > 碰 > 过。"""
    legal = _legal(obs)
    if "HU" in legal:
        # 凑桌 bot：不轻易胡——点炮/抢杠按概率放掉（自摸走 turn 分支，不在这里）
        if rng.random() < HU_PASS_PROB:
            return "PASS" if "PASS" in legal else "STAY"
        return "HU"
    if "GANG" in legal:
        if not smart:
            return "GANG"
        # 明杠：不破清一色就杠
        last = _visible(obs).get("last_discard") or {}
        text = last.get("tile") or ""
        counts = _counts(_hand(obs))
        suits = [sum(counts[s * 9: s * 9 + 9]) for s in range(3)]
        honors = sum(counts[HONOR_START:])
        if text:
            kind = parse_tile(text)
            if max(suits) >= 10 and honors == 0 and kind // 9 != suits.index(max(suits)):
                pass
            else:
                return "GANG"
        else:
            return "GANG"
    if "PENG" in legal:
        if not smart:
            return "PENG" if rng.random() < 0.6 else "PASS"
        if _should_peng(obs):
            return "PENG"
    if "PASS" in legal:
        return "PASS"
    return "STAY"


# ---------------------------------------------------------------- 三档入口

def tier0_random(obs, rng):
    legal = _legal(obs)
    if "HU" in legal:
        if "PASS" in legal and rng.random() < HU_PASS_PROB:
            return {"action": "PASS"}
        return {"action": "HU"}
    pool = [a for a in legal if a != "STAY"]
    jk = _joker_kind(obs)
    keep = [a for a in pool if not _is_joker_discard(a, jk)]
    if keep:
        pool = keep
    if not pool:
        return {"action": "STAY"}
    return {"action": pool[rng.randrange(len(pool))]}


def tier1_balanced(obs, rng):
    """稳：精确向听 + 进张，不算番、不防守。"""
    legal = _legal(obs)
    if "PASS" in legal:                      # 应答态统一走 _claim（内含「不轻易胡」）
        return {"action": _claim(obs, rng, smart=False)}
    if "HU" in legal:
        return {"action": "HU"}
    for name in legal:
        if name.startswith("BUGANG:") or name.startswith("GANG:"):
            return {"action": name}
    name = _best_discard(obs, fan_aware=False, defend=False)
    if name:
        return {"action": name}
    return {"action": "STAY"}


def tier2_shanten(obs, rng):
    """狠：牌效 + 番数期望 + 防守 + 鸣牌核算。"""
    legal = _legal(obs)
    if "PASS" in legal:                      # 应答态统一走 _claim（内含「不轻易胡」）
        return {"action": _claim(obs, rng, smart=True)}
    if "HU" in legal:
        return {"action": "HU"}

    gangs = [a for a in legal if a.startswith("GANG:") or a.startswith("BUGANG:")]
    if gangs:
        pick = [a for a in gangs if _should_gang_turn(obs, a)]
        if pick:
            return {"action": pick[0]}

    name = _best_discard(obs, fan_aware=True, defend=True)
    if name:
        return {"action": name}
    return {"action": "STAY"}

