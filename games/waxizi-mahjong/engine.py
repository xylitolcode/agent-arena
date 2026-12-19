"""瓦西子麻将（透明牌推倒胡，四人）：广东推倒胡内核 + 鹫巢麻将透明牌机制。

平台薄内核六方法实现（duck-typed，不 import 平台层、不 import 其它游戏包，纯标准库）：
  init / observe / step / result / is_terminal / hash
  外加可选钩子 spectate(state)：观战全局明牌帧（四家手牌全亮），只给观众通道与回放用。

引擎分层（每层都能脱离对局单测）：
  1) 牌编码：34 种牌 x 4 张 = 136；红中当赖子
  2) 发牌引擎：build_wall / roll_dice / roll_dealer / open_offset / deal_opening / draw / draw_tail
  3) 胡牌判定：赖子感知（红中可以当任意牌）
  4) 番种表：FAN_TABLE 数据驱动，加番种只往表里塞一条
  5) 对局状态机：turn（出牌方）→ claim（响应方）→ 结算帧 → 下一盘
  6) 结算：番数 → 分，自摸三家付、点炮一家付；胡牌后买马另算

规则取舍（瓦西子 = 推倒胡 + 红中赖子 + 买马 + 透明牌 + 发牌做局，刻意收窄以适合 Agent 对战）：
  - **透明牌**：每种牌 4 张副本里 2 张是玻璃牌（对全桌明牌）、2 张是暗牌（只对自己明牌）。
    透明标记绑定物理牌副本，跟牌走；胡牌/向听/番种只吃 kind，不看标记。
    碰/杠默认用透明副本，带 `:OPAQUE` 后缀才用暗牌；打牌同理。
  - **发牌做局（rig，默认开）**：发牌后把各座起手与牌墙尾部「整张对换」，朝「混一色 / 七对」
    方向补到近听档，缓解真实概率下大牌极难出现的观感问题。只置换不改牌种总数，每种仍 4 张、
    每种玻璃牌数不变，零和与可复现性全保；`rig=false` 或 `rig_prob=0` 即回到纯随机发牌。
  - **70 张流局**：全场累计打满 `discard_limit`（默认 70）张立即流局，该张不进响应。
    流局时未听家各付 1 分给听家（`liuju_noten_penalty`），零和。
  - **不能吃**，只能碰、杠、胡；无花牌。番种见第 4 节。
  - **红中（kind 31）是赖子**：可以当任意牌用来胡；不能碰、不能杠、不能当别人打的牌
    去响应（打出去的红中是废牌，无人可碰/杠/胡）；碰杠只能用真牌。
  - 杠分三种：暗杠、补杠、明杠，一律从牌墙尾部补一张（岭上牌）。补杠可被抢杠胡。
  - **杠立即结算**：明杠由被杠的那家（放铳者）独付 `gang_score`（默认 1）；
    暗杠与补杠由另外三家各付 `gang_score`，杠家收三份。杠分当场进 `scores`，
    与本盘胡牌番分分开记在 `gang_deltas`，不占番、不吃 `fan_cap`。
  - 响应优先级：胡 > 杠 > 碰；同类按出牌者下家起顺序（截胡，不一炮多响）。
  - 牌墙剩 wall_reserve 张（默认 8）时不再摸牌，本盘流局。
  - 一局打 max_hands 盘（默认 4）；庄家胡则连庄，否则庄位下移。
  - **骰子定庄**：第一盘四家各摇两骰，总点数最大者坐庄（平点只重摇并列者）；
    庄家那两颗骰子直接当第一盘开牌骰。之后庄家胡则连庄，否则庄位下移。
  - **东南西北**：门风跟着庄位走（庄=东，下家=南，对家=西，上家=北）；
    圈风按盘次转（第 1 盘东、第 2 盘南、第 3 盘西、第 4 盘北，超过 4 盘循环）。
    门风刻 / 圈风刻各 +1 番，可叠加（只数真牌，赖子不充作风刻）。
  - **买马**：有人胡牌后自动结算（流局不买），从牌墙尾部倒着取 horse_count 张马牌：
    数字牌 1/5/9 或风牌「东」→ 中马 +1；红中 → 红中马 +2（不叠加中马）；
    其余不中。每 1 分三家各付 1 分、胡牌者收三家（+3），与番分相加，仍是零和。

牌面用 0..33 的 kind 整数（胡牌/番种只看 kind）；四张副本另用布尔标记区分玻璃牌与暗牌：
  0..8   一万..九万
  9..17  一筒..九筒
  18..26 一条..九条
  27..33 东南西北中发白
字符串形如 "5w"、"3t"、"9s"、"C"（中）。
"""
from __future__ import annotations

import hashlib
import random
from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Callable

# ---------------------------------------------------------------- 牌编码

SUITS = ("w", "t", "s")                 # 万 筒 条
SUIT_NAMES = ("万", "筒", "条")
HONORS = ("E", "S", "W", "N", "C", "F", "P")   # 东南西北 中发白
HONOR_NAMES = ("东", "南", "西", "北", "中", "发", "白")

KIND_COUNT = 34
COPIES = 4
HONOR_START = 27                          # 字牌起始 kind（东南西北中发白）
WALL_SIZE = KIND_COUNT * COPIES          # 136
WALL_STACKS = WALL_SIZE // 2             # 68 墩

JOKER_KIND = 31                          # 红中（东南西北中发白 里的第 5 张）：赖子
JOKER_NAME = "红中（赖子）"

# 东南西北：0 东 / 1 南 / 2 西 / 3 北。kind 27..30 与之一一对应。
WIND_NAMES = ("东", "南", "西", "北")
WIND_KINDS = (27, 28, 29, 30)

HORSE_ZHONG = "zhong"                    # 中马
HORSE_RED = "red"                        # 红中马
HORSE_MISS = "miss"                      # 不中
DEFAULT_HORSE_COUNT = 2

PHASE_TURN = "turn"
PHASE_CLAIM = "claim"
PHASE_OVER = "over"

CLAIM_DISCARD = "discard"
CLAIM_ROB_GANG = "rob_gang"

STAY = "STAY"
PASS = "PASS"
HU = "HU"
PENG = "PENG"
GANG = "GANG"

MELD_PENG = "peng"
MELD_GANG = "gang"
MELD_ANGANG = "angang"

DEFAULT_FAN_CAP = 8
GANG_SCORE_DEFAULT = 1
GANG_BUGANG = "bugang"                   # 补杠的结算口径标签（副露类型仍记作 gang）
GANG_LABEL = {MELD_GANG: "明杠", MELD_ANGANG: "暗杠", GANG_BUGANG: "补杠"}
DORA_POINT = 1                           # 每张宝牌额外 +1 分（三家各付，不吃番/不买马）

# 发牌做局（牌力地板）默认值：四座都朝「混一色 / 七对」方向补到「近听」档（实测甜点）。
# 说明：受牌张守恒所限，只有补到“近听/即听”才真能在实战里开出大牌；温和档转化不出来。
RIG_TYPES_DEFAULT = ("hun_yi", "qi_dui")
RIG_FLOOR_MIX_DEFAULT = 12               # 单门+字牌 >= 12（近听混一色）
RIG_FLOOR_PAIR_DEFAULT = 6               # 对子 >= 6（七对即听）
RIG_BUDGET_DEFAULT = 8                   # 每座最多对换 8 张（强度刻度）
RIG_PROB_DEFAULT = 0.6                   # 每盘触发做局概率（<1 留出纯随机的“真局”，不易被看穿）
RIG_SEATS_DEFAULT = 1                    # 每盘做局几座（1 = 只做一座，最不容易被看穿）

TRANSPARENT_PER_KIND_DEFAULT = 2          # 每种牌 2 张玻璃牌 + 2 张暗牌（半明半暗变体）
DISCARD_LIMIT_DEFAULT = 70                # 全场出牌满 70 张立即流局
OPAQUE_SUFFIX = ":OPAQUE"                 # 显式用暗牌副本的动作后缀
HIDDEN_MARK = "?"                         # 公开牌面视图里暗牌占位符（牌面未知，不能当牌面解析）


def tile_str(kind: int) -> str:
    """kind -> "5w" / "1t" / "9s" / "C"。越界抛 ValueError。"""
    if not 0 <= kind < KIND_COUNT:
        raise ValueError(f"牌超出 0..33: {kind}")
    if kind < 27:
        return f"{kind % 9 + 1}{SUITS[kind // 9]}"
    return HONORS[kind - 27]


def parse_tile(text: str) -> int:
    """"5w" / "C" -> kind。"""
    s = str(text).strip()
    if not s:
        raise ValueError("空牌面")
    head = s[0].upper()
    if head in HONORS:
        return 27 + HONORS.index(head)
    if len(s) < 2:
        raise ValueError(f"牌面格式应为 1w..9s: {text!r}")
    rank = int(s[0])
    suit = s[1].lower()
    if not 1 <= rank <= 9 or suit not in SUITS:
        raise ValueError(f"牌面格式应为 1w..9s: {text!r}")
    return SUITS.index(suit) * 9 + (rank - 1)


def tile_name(kind: int) -> str:
    """中文牌名，沙盘与日志用。"""
    if kind < 27:
        return f"{kind % 9 + 1}{SUIT_NAMES[kind // 9]}"
    return HONOR_NAMES[kind - 27]


def tiles_str(tiles) -> str:
    return " ".join(tile_str(t) for t in sorted(tiles))


def _counts(tiles) -> list[int]:
    out = [0] * KIND_COUNT
    for t in tiles:
        out[t] += 1
    return out


def _split_jokers(tiles, joker_kind: int | None) -> tuple[list[int], int]:
    """把手牌拆成（真牌表, 赖子张数）。joker_kind 为 None 时全部当真牌。"""
    if joker_kind is None:
        return list(tiles), 0
    real: list[int] = []
    jokers = 0
    for t in tiles:
        if t == joker_kind:
            jokers += 1
        else:
            real.append(t)
    return real, jokers


# ---------------------------------------------------------------- 2) 发牌引擎
#
# 这一节不碰对局状态，输入输出都是朴素类型，可以单独跑、单独测：
#   wall = build_wall(rng)              # 136 张洗好的牌
#   dice = roll_dice(rng)               # 两颗骰子
#   wall = rotate_wall(wall, offset)    # 转到开牌位
#   hands, pos = deal_opening(wall, dealer=0, seats=4)
#   kind, pos = draw_from_wall(wall, pos)      # 正常摸牌
#   kind, tail = draw_from_tail(wall, tail)    # 杠后岭上牌

def build_wall(rng: random.Random) -> tuple[int, ...]:
    """按 seed 洗出 136 张牌（每种牌 4 张副本，kind 序列）。"""
    tiles = [k for k in range(KIND_COUNT) for _ in range(COPIES)]
    rng.shuffle(tiles)
    return tuple(tiles)


def assign_transparency(rng: random.Random, wall: tuple[int, ...],
                        transparent_per_kind: int = TRANSPARENT_PER_KIND_DEFAULT) -> tuple[bool, ...]:
    """给牌墙每张物理牌标 glass(True) / opaque(False)。

    每种牌随机挑 `COPIES - transparent_per_kind` 张设为暗牌，其余为玻璃牌；
    同 seed 同墙必然同一标记序列。
    """
    if not 0 <= transparent_per_kind <= COPIES:
        raise ValueError(f"transparent_per_kind 应在 0..4，收到 {transparent_per_kind}")
    opaque_n = COPIES - transparent_per_kind
    flags = [True] * len(wall)
    for kind in range(KIND_COUNT):
        idxs = [i for i, t in enumerate(wall) if t == kind]
        rng.shuffle(idxs)
        for i in idxs[:opaque_n]:
            flags[i] = False
    return tuple(flags)


def rotate_marked(wall: tuple[int, ...], flags: tuple[bool, ...],
                  offset: int) -> tuple[tuple[int, ...], tuple[bool, ...]]:
    """牌墙与透明标记一起旋转，保持一一对应。"""
    if not wall:
        return wall, flags
    k = offset % len(wall)
    return wall[k:] + wall[:k], flags[k:] + flags[:k]


def masked_view(kinds, flags) -> list[str]:
    """公开牌面视图：明牌显示牌面，暗牌用 ? 占位（不泄露暗牌牌面）。"""
    return [tile_str(k) if flag else HIDDEN_MARK for k, flag in zip(kinds, flags)]


def _sort_hand_marked(kinds, flags):
    """手牌按 kind 升序存，透明标记必须跟着同一张牌一起排。"""
    pairs = sorted(zip(kinds, flags), key=lambda p: p[0])
    return tuple(p[0] for p in pairs), tuple(p[1] for p in pairs)


def deal_opening_marked(wall: tuple[int, ...], flags: tuple[bool, ...],
                        dealer: int, seats: int = 4):
    """起手发牌（带透明标记）：返回 (hands, hand_flags, 下一张墙位置)。"""
    if seats < 2:
        raise ValueError(f"至少 2 座，收到 {seats}")
    if len(wall) < seats * 13:
        raise ValueError("牌墙不够起手 13 张")
    hands = [[] for _ in range(seats)]
    marks = [[] for _ in range(seats)]
    order = [(dealer + i) % seats for i in range(seats)]
    pos = 0
    for _ in range(3):
        for s in order:
            hands[s].extend(wall[pos:pos + 4])
            marks[s].extend(flags[pos:pos + 4])
            pos += 4
    for s in order:
        hands[s].append(wall[pos])
        marks[s].append(flags[pos])
        pos += 1
    out_h, out_m = [], []
    for s in range(seats):
        hs, ms = _sort_hand_marked(hands[s], marks[s])
        out_h.append(hs)
        out_m.append(ms)
    return tuple(out_h), tuple(out_m), pos


# ---------------------------------------------------------------- 发牌做局（牌力地板）
# 思路：在发好牌、转到开牌位之后，把「某座会拿到的那 13 张」与牌墙尾部（未发的摸牌堆）
# 做「整张（牌面+透明标记）对换」，让起手更贴近「混一色 / 七对」方向。只置换不改牌种总数，
# 因而每种仍 4 张、每种玻璃牌张数不变，零和与可复现性全保。

def opening_positions(dealer: int, seats: int = 4):
    """复刻 deal_opening_marked 的发牌顺序，返回 (每座会拿到的牌墙下标, 发完后的摸牌位)。"""
    order = [(dealer + i) % seats for i in range(seats)]
    slots = [[] for _ in range(seats)]
    pos = 0
    for _ in range(3):
        for s in order:
            slots[s].extend(range(pos, pos + 4))
            pos += 4
    for s in order:
        slots[s].append(pos)
        pos += 1
    return slots, pos


def _keep_value(kind: int, cnt, target: set) -> float:
    """一张牌在「混一色」方向下的保留价值：同种越多越该留，同花相邻也算连张。"""
    v = 10.0 * cnt.get(kind, 0)
    if kind in target and kind < HONOR_START:
        suit, rank = divmod(kind, 9)
        for d in (-2, -1, 1, 2):
            r = rank + d
            if 0 <= r < 9:
                v += 3.0 * cnt.get(suit * 9 + r, 0)
    return v


def _rig_seat_mix(w, f, slots, floor: int, rest_start: int) -> bool:
    """把某座起手往「混一色」方向补一张（一次对换）；已达标或无牌可换返回 False。"""
    hand = [w[i] for i in slots]
    cnt = Counter(hand)
    suits = [sum(cnt.get(s * 9 + r, 0) for r in range(9)) for s in range(3)]
    best = max(range(3), key=lambda s: suits[s])
    target = set(range(best * 9, best * 9 + 9)) | set(range(HONOR_START, KIND_COUNT))
    if sum(1 for k in hand if k in target) >= floor:
        return False
    out_idxs = [i for i in slots if w[i] not in target and w[i] != JOKER_KIND]
    if not out_idxs:
        return False
    out_i = min(out_idxs, key=lambda i: _keep_value(w[i], cnt, target))
    donor_qs = [q for q in range(rest_start, len(w)) if w[q] in target]
    if not donor_qs:
        return False
    c2 = cnt.copy()
    c2[w[out_i]] -= 1
    q = max(donor_qs, key=lambda q: _keep_value(w[q], c2, target))
    w[out_i], w[q] = w[q], w[out_i]
    f[out_i], f[q] = f[q], f[out_i]
    return True


def _rig_seat_pairs(w, f, slots, floor: int, rest_start: int) -> bool:
    """把某座起手往「七对」方向补一对（一次对换）；已达标或无牌可换返回 False。"""
    hand = [w[i] for i in slots]
    cnt = Counter(hand)
    pairs = sum(1 for k, c in cnt.items() if c >= 2 and k != JOKER_KIND)
    if cnt.get(JOKER_KIND, 0) >= 1:            # 赖子当半个对子算
        pairs += 1
    if pairs >= floor:
        return False
    singles = [k for k, c in cnt.items() if c == 1 and k != JOKER_KIND]
    if len(singles) < 2:
        return False
    for x in singles:                          # x = 想凑成对的那个单张
        donor_qs = [q for q in range(rest_start, len(w)) if w[q] == x]
        if not donor_qs:
            continue
        for y in singles:                      # y = 拿去换掉的另一个单张
            if y == x:
                continue
            out_idxs = [i for i in slots if w[i] == y]
            if not out_idxs:
                continue
            out_i, q = out_idxs[0], donor_qs[0]
            w[out_i], w[q] = w[q], w[out_i]
            f[out_i], f[q] = f[q], f[out_i]
            return True
    return False


def rig_deal(wall, flags, dealer: int, types, floor_mix: int, floor_pair: int,
             budget: int, rng: random.Random, seats: int = 4, rig_seats: int = 4):
    """发牌做局：随机挑 rig_seats 座，各朝目标方向补几张（最多 budget 次对换）。

    rig_seats 越小越自然（每盘只让 1 座起手偏强，其余纯随机，最不容易被看穿）。
    返回 (wall, flags)。
    """
    w, f = list(wall), list(flags)
    types = tuple(t for t in types if t in ("hun_yi", "qi_dui"))
    if not types or budget <= 0:
        return tuple(w), tuple(f)
    slots, rest = opening_positions(dealer, seats)
    rig_seats = max(1, min(int(rig_seats), seats))
    chosen = rng.sample(range(seats), rig_seats)        # 随机挑做局座（轮转式，长期公平）
    offset = rng.randrange(len(types))                  # 让混一色/七对错开
    dirs = {s: types[(i + offset) % len(types)] for i, s in enumerate(chosen)}
    for _ in range(budget):
        progressed = False
        for s in chosen:
            if dirs[s] == "hun_yi":
                progressed |= _rig_seat_mix(w, f, slots[s], floor_mix, rest)
            elif dirs[s] == "qi_dui":
                progressed |= _rig_seat_pairs(w, f, slots[s], floor_pair, rest)
        if not progressed:
            break
    return tuple(w), tuple(f)


def roll_dice(rng: random.Random) -> tuple[int, int]:
    """两颗骰子，各 1..6。"""
    return (rng.randint(1, 6), rng.randint(1, 6))


def roll_dealer(rng: random.Random, seats: int = 4) -> tuple[int, tuple[tuple[int, int], ...]]:
    """骰子定庄：四家各摇两颗骰子，总点数最大者坐庄。

    平点只让并列者重摇，直到分出唯一最大。返回 (庄家座位, 各家最终骰子)；
    rolls[i] 是该座最后一轮的两颗骰子（输家保留首轮点数）。同一 rng 序列必然同一结果。
    """
    if seats < 2:
        raise ValueError(f"定庄至少 2 座，收到 {seats}")
    rolls = [roll_dice(rng) for _ in range(seats)]
    while True:
        totals = [a + b for a, b in rolls]
        best = max(totals)
        winners = [i for i, t in enumerate(totals) if t == best]
        if len(winners) == 1:
            return winners[0], tuple(rolls)
        for i in winners:
            rolls[i] = roll_dice(rng)


def horse_of(kind: int, winner_seat: int, seats: int = 4) -> dict:
    """一张马牌的归属与分值（以胡牌者为基准）。

    - 红中（kind 31）：红中马 +2，归属胡牌者；
    - 数字牌 1/5/9：中马 +1，归属胡牌者；2/6 下家、3/7 对家、4/8 上家（不中）；
    - 风牌 东：中马 +1；南/西/北 分别归属下家/对家/上家（不中）；
    - 发 / 白：无主，不中。
    """
    if kind == JOKER_KIND:
        return {"kind": kind, "tile": tile_str(kind), "reason": HORSE_RED,
                "hit": True, "points": 2, "seat": winner_seat}
    if kind >= HONOR_START:
        if kind < HONOR_START + len(WIND_KINDS):     # 东0 南1 西2 北3；发白不中
            rel = kind - HONOR_START
            target = (winner_seat + rel) % seats
            if rel == 0:
                return {"kind": kind, "tile": tile_str(kind), "reason": HORSE_ZHONG,
                        "hit": True, "points": 1, "seat": winner_seat}
            return {"kind": kind, "tile": tile_str(kind), "reason": HORSE_MISS,
                    "hit": False, "points": 0, "seat": target}
        return {"kind": kind, "tile": tile_str(kind), "reason": HORSE_MISS,
                "hit": False, "points": 0, "seat": -1}
    rank = kind % 9 + 1
    if rank in (1, 5, 9):
        return {"kind": kind, "tile": tile_str(kind), "reason": HORSE_ZHONG,
                "hit": True, "points": 1, "seat": winner_seat}
    rel = 1 if rank in (2, 6) else (2 if rank in (3, 7) else 3)
    return {"kind": kind, "tile": tile_str(kind), "reason": HORSE_MISS,
            "hit": False, "points": 0, "seat": (winner_seat + rel) % seats}


def dora_kind(indicator: int) -> int:
    """宝牌指示牌 -> 宝牌：数牌同门顺延(9→1)、风牌东→南→西→北→东、
    三元牌按 中→白→发→中（即白→发、发→中、中→白）。"""
    if indicator < 27:
        base = indicator - indicator % 9
        return base + (indicator - base + 1) % 9
    if indicator <= 30:                       # 东南西北 27..30
        return 27 + (indicator - 27 + 1) % 4
    return {31: 33, 32: 31, 33: 32}[indicator]   # C中→P白 / F发→C中 / P白→F发


def dora_kinds(indicators) -> tuple[int, ...]:
    """一组指示牌对应的宝牌牌种。"""
    return tuple(dora_kind(i) for i in indicators)


def open_offset(dice: tuple[int, int]) -> int:
    """骰子点数 -> 开牌位（以牌为单位，偶数对齐到墩）。

    真实流程是「点数和从庄家起数墩、再按点数较小者数垛」，观感上等价于
    在牌墙上落一个固定的开口。这里保住「同一 seed 必然同一开口 + 点数可见」，
    不追求还原摸牌手势。
    """
    total = sum(dice)
    stack = (total - 1) % WALL_STACKS
    return stack * 2


def rotate_wall(wall: tuple[int, ...], offset: int) -> tuple[int, ...]:
    """把牌墙转到开牌位：offset 之后的牌排在最前，剩下绕回尾部。"""
    if not wall:
        return wall
    k = offset % len(wall)
    return wall[k:] + wall[:k]


def deal_opening(wall: tuple[int, ...], dealer: int, seats: int = 4) -> tuple[list[list[int]], int]:
    """起手发牌：庄闲各 13 张。

    顺序：从庄家起每家 4 张，连发 3 轮（12 张），再每家 1 张（13 张）。
    庄家的第 14 张由开局摸牌补，与真实「庄家多摸一张」一致。
    返回 (hands, 下一张的墙位置)。
    """
    if seats < 2:
        raise ValueError(f"至少 2 座，收到 {seats}")
    if len(wall) < seats * 13:
        raise ValueError(f"牌墙只有 {len(wall)} 张，不够 {seats} 家起手 13 张")
    hands: list[list[int]] = [[] for _ in range(seats)]
    order = [(dealer + i) % seats for i in range(seats)]
    pos = 0
    for _ in range(3):
        for s in order:
            hands[s].extend(wall[pos:pos + 4])
            pos += 4
    for s in order:
        hands[s].append(wall[pos])
        pos += 1
    return hands, pos


def draw_from_wall(wall: tuple[int, ...], pos: int) -> tuple[int, int]:
    """正常摸牌：取 pos 处一张，返回 (kind, 新 pos)。"""
    if pos >= len(wall):
        raise IndexError("牌墙已摸空")
    return wall[pos], pos + 1


def draw_from_tail(wall: tuple[int, ...], tail: int) -> tuple[int, int]:
    """杠后岭上牌：从牌墙尾部倒着取，返回 (kind, 新 tail)。"""
    if tail < 0:
        raise IndexError("牌墙尾部已取空")
    return wall[tail], tail - 1


# ---------------------------------------------------------------- 3) 胡牌判定
#
# 赖子（红中）当任意牌用，所以拆解要「真牌 + 赖子填充」一起来。
# 做法：先定雀头（可真可赖），剩下的面子交给 _melds_ok 递归，
# 递归时永远拿手里最小的真牌去配，它的去处只有两种：刻子、顺子。

@lru_cache(maxsize=262144)
def _melds_ok(key: tuple[int, ...], need: int, jokers: int, peng_only: bool) -> bool:
    """key（34 张计数，已剔除赖子）能否配上 jokers 张赖子拆成 need 个面子。"""
    if need == 0:
        return jokers == 0 and not any(key)
    first = -1
    for k in range(KIND_COUNT):
        if key[k]:
            first = k
            break
    if first < 0:
        # 只剩赖子：三张赖子当一个面子
        return jokers == 3 * need

    count = key[first]
    # a) 刻子：用 t 张真牌 + (3-t) 张赖子
    for t in range(min(3, count), 0, -1):
        need_j = 3 - t
        if need_j > jokers:
            continue
        nk = list(key)
        nk[first] = count - t
        if _melds_ok(tuple(nk), need - 1, jokers - need_j, peng_only):
            return True
    if peng_only:
        return False

    # b) 顺子：最小的真牌一定被用上，枚举它在顺子里当第几张
    if first < 27:
        for off in (0, 1, 2):
            start = first - off
            if start < 0 or start // 9 != first // 9 or start % 9 > 6:
                continue
            others = [k for k in (start, start + 1, start + 2) if k != first]
            for use_a in ((True, False) if key[others[0]] else (False,)):
                for use_b in ((True, False) if key[others[1]] else (False,)):
                    need_j = (0 if use_a else 1) + (0 if use_b else 1)
                    if need_j > jokers:
                        continue
                    nk = list(key)
                    nk[first] = count - 1
                    if use_a:
                        nk[others[0]] -= 1
                    if use_b:
                        nk[others[1]] -= 1
                    if min(nk) < 0:
                        continue
                    if _melds_ok(tuple(nk), need - 1, jokers - need_j, peng_only):
                        return True
    return False


def is_seven_pairs(tiles, joker_kind: int | None = None) -> bool:
    """七对：14 张、成 7 对（四张算两对）。赖子可以补单张。"""
    tiles = tuple(tiles)
    if len(tiles) != 14:
        return False
    real, jokers = _split_jokers(tiles, joker_kind)
    counts = Counter(real)
    pairs = sum(c // 2 for c in counts.values())
    singles = sum(1 for c in counts.values() if c % 2)
    if jokers < singles:
        return False
    if (jokers - singles) % 2:
        return False
    return pairs + singles + (jokers - singles) // 2 == 7


def _has_quad(tiles, joker_kind: int | None) -> bool:
    """有没有真牌四张（豪华七对判定；赖子不算四张）。"""
    real, _ = _split_jokers(tiles, joker_kind)
    return any(c >= 4 for c in Counter(real).values())


def _peng_shape(tiles, melds_left: int, joker_kind: int | None) -> bool:
    """能否拆成「全刻子 + 将」（碰碰胡）。"""
    tiles = tuple(tiles)
    if len(tiles) != melds_left * 3 + 2:
        return False
    real, jokers = _split_jokers(tiles, joker_kind)
    key = tuple(_counts(real))
    for p in range(KIND_COUNT):
        if key[p] >= 2:
            nk = list(key)
            nk[p] -= 2
            if _melds_ok(tuple(nk), melds_left, jokers, True):
                return True
        if key[p] >= 1 and jokers >= 1:
            nk = list(key)
            nk[p] -= 1
            if _melds_ok(tuple(nk), melds_left, jokers - 1, True):
                return True
    if jokers >= 2:
        return _melds_ok(key, melds_left, jokers - 2, True)
    return False


def is_winning(tiles, melds: int = 0, joker_kind: int | None = JOKER_KIND) -> bool:
    """手牌 + 副露数是否成胡。

    melds 是已经亮出的面子数（碰/杠各算 1 组），手里只需再凑 4-melds 个面子 + 1 将。
    七对只在全暗（melds == 0）时成立。
    """
    tiles = tuple(tiles)
    need = 4 - int(melds)
    if need < 0:
        return False
    if len(tiles) != need * 3 + 2:
        return False
    if melds == 0 and is_seven_pairs(tiles, joker_kind):
        return True
    real, jokers = _split_jokers(tiles, joker_kind)
    key = tuple(_counts(real))
    for p in range(KIND_COUNT):
        if key[p] >= 2:
            nk = list(key)
            nk[p] -= 2
            if _melds_ok(tuple(nk), need, jokers, False):
                return True
        if key[p] >= 1 and jokers >= 1:
            nk = list(key)
            nk[p] -= 1
            if _melds_ok(tuple(nk), need, jokers - 1, False):
                return True
    if jokers >= 2 and _melds_ok(key, need, jokers - 2, False):
        return True
    return False


def waiting_tiles(tiles, melds: int = 0, joker_kind: int | None = JOKER_KIND) -> list[int]:
    """听牌判定：补哪几张能胡（0..33）。"""
    have = _counts(tiles)
    out = []
    for k in range(KIND_COUNT):
        if have[k] >= COPIES:
            continue
        if is_winning(tuple(tiles) + (k,), melds, joker_kind):
            out.append(k)
    return out


def _shanten_greedy(tiles, melds: int = 0, joker_kind: int | None = JOKER_KIND) -> int:
    """向听数的贪心近似（0 即听牌，-1 已胡）。

    正式公式要枚举雀头与拆解方式；这里按「面子优先 → 对子 → 搭子」贪心取，
    赖子按「每张抵 2 向听」粗算，只给基线 bot 比较候选打牌用，不保证精确。
    """
    tiles = tuple(tiles)
    if is_winning(tiles, melds, joker_kind):
        return -1
    real, jokers = _split_jokers(tiles, joker_kind)
    counts = _counts(real)
    need = 4 - int(melds)                      # 手里还缺几个面子
    sets = 0
    for k in range(KIND_COUNT):                # 刻子
        while counts[k] >= 3 and sets < need:
            counts[k] -= 3
            sets += 1
    for k in range(27):                        # 顺子
        while k % 9 <= 6 and sets < need and counts[k] and counts[k + 1] and counts[k + 2]:
            counts[k] -= 1
            counts[k + 1] -= 1
            counts[k + 2] -= 1
            sets += 1
    pairs = sum(c // 2 for c in counts)
    if pairs and sets < need:                  # 留一个对子当搭子，剩下的算将
        left = counts[:]
        for k in range(KIND_COUNT):
            if left[k] >= 2:
                left[k] -= 2
                pairs -= 1
                break
        counts = left
    partial = pairs
    for k in range(27):
        if partial >= need - sets:
            break
        if k % 9 <= 7 and counts[k] and counts[k + 1]:
            counts[k] -= 1
            counts[k + 1] -= 1
            partial += 1
        elif k % 9 <= 6 and counts[k] and counts[k + 2]:
            counts[k] -= 1
            counts[k + 2] -= 1
            partial += 1
    partial = min(partial, max(0, need - sets))
    shanten = 8 - 2 * sets - partial
    if jokers:
        shanten -= 2 * min(jokers, 4)
    return max(-1, shanten)


# --- 3.5) 精确向听 ---------------------------------------------------
#
# 上面那个贪心版只当兜底。沙盘显示和 bot 决策都走下面这套：
# 按万/筒/条/字四门分别枚举拆解方案，再用 DP 合成 (面子, 搭子, 将)。

_OPT_CACHE: dict = {}
_SH_CACHE: dict = {}


def _suit_options(seg, allow_seq: bool):
    """一门牌的拆解方案集合 {(面子, 搭子, 将)}，面子+搭子 ≤ 4。"""
    key = (seg, allow_seq)
    hit = _OPT_CACHE.get(key)
    if hit is not None:
        return hit
    c = list(seg)
    n = len(c)
    out = set()

    def dfs(i, m, t, p):
        if m + t > 4:
            return
        while i < n and c[i] == 0:
            i += 1
        if i >= n:
            out.add((m, t, p))
            return
        if c[i] >= 3:                                             # 刻子
            c[i] -= 3
            dfs(i, m + 1, t, p)
            c[i] += 3
        if allow_seq and i + 2 < n and c[i + 1] and c[i + 2]:      # 顺子
            c[i] -= 1
            c[i + 1] -= 1
            c[i + 2] -= 1
            dfs(i, m + 1, t, p)
            c[i] += 1
            c[i + 1] += 1
            c[i + 2] += 1
        if c[i] >= 2:                                             # 对子：当将 / 当搭子
            c[i] -= 2
            if not p:
                dfs(i, m, t, 1)
            if m + t < 4:
                dfs(i, m, t + 1, p)
            c[i] += 2
        if allow_seq and i + 1 < n and c[i + 1] and m + t < 4:     # 两面/边张
            c[i] -= 1
            c[i + 1] -= 1
            dfs(i, m, t + 1, p)
            c[i] += 1
            c[i + 1] += 1
        if allow_seq and i + 2 < n and c[i + 2] and m + t < 4:     # 嵌张
            c[i] -= 1
            c[i + 2] -= 1
            dfs(i, m, t + 1, p)
            c[i] += 1
            c[i + 2] += 1
        c[i] -= 1                                                 # 浮牌
        dfs(i, m, t, p)
        c[i] += 1

    dfs(0, 0, 0, 0)
    _OPT_CACHE[key] = out
    return out


def _shanten_plain(counts, melds: int) -> int:
    """不含赖子的精确向听。"""
    key = (counts, melds)
    hit = _SH_CACHE.get(key)
    if hit is not None:
        return hit
    states = {(0, 0, 0)}
    for idx in range(4):
        if idx < 3:
            opts = _suit_options(tuple(counts[idx * 9: idx * 9 + 9]), True)
        else:
            opts = _suit_options(tuple(counts[27:34]), False)
        nxt = set()
        for m0, t0, p0 in states:
            for m1, t1, p1 in opts:
                m = m0 + m1
                if m > 4:
                    continue
                nxt.add((m, min(t0 + t1, 4 - m), p0 | p1))
        states = nxt
    need = 4 - melds
    best = 99
    for m, t, p in states:
        m2 = min(m, need)
        val = 8 - 2 * (m2 + melds) - min(t, max(0, need - m2)) - p
        if val < best:
            best = val
    if len(_SH_CACHE) > 400000:
        _SH_CACHE.clear()
    _SH_CACHE[key] = best
    return best


def _joker_spots(counts):
    """赖子具体化的候选牌面：手牌本身 + 同花色 ±1/±2 邻张；有字牌就带全字牌。"""
    spots = set()
    has_honor = False
    for k in range(KIND_COUNT):
        if not counts[k]:
            continue
        spots.add(k)
        if k >= HONOR_START:
            has_honor = True
            continue
        base = k - k % 9
        for step in (-2, -1, 1, 2):
            n = k + step
            if 0 <= n - base < 9:
                spots.add(n)
    if has_honor:
        spots.update(range(HONOR_START, KIND_COUNT))
    if not spots:
        spots = set(range(KIND_COUNT))
    return tuple(sorted(spots))


def _shanten_with(base, melds: int, jokers: int) -> int:
    if jokers <= 0:
        return _shanten_plain(base, melds)
    key = (base, melds, jokers)
    hit = _SH_CACHE.get(key)
    if hit is not None:
        return hit
    spots = _joker_spots(base)
    if len(spots) > 7:
        spots = spots[:7]
    best = 99
    for k in spots:
        if base[k] >= COPIES:
            continue
        c = list(base)
        c[k] += 1
        val = _shanten_with(tuple(c), melds, jokers - 1)
        if val < best:
            best = val
            if best <= -1:
                break
    best = max(-1, best)
    if len(_SH_CACHE) > 400000:
        _SH_CACHE.clear()
    _SH_CACHE[key] = best
    return best


def shanten_counts(counts, melds: int = 0, joker_kind: int | None = JOKER_KIND) -> int:
    """向听数（0 听牌、-1 已胡）。counts 是含赖子的手牌计数。"""
    counts = tuple(counts)
    base = list(counts)
    jokers = 0
    if joker_kind is not None:
        jokers = base[joker_kind]
        base[joker_kind] = 0
    return _shanten_with(tuple(base), int(melds), jokers)


def shanten(tiles, melds: int = 0, joker_kind: int | None = JOKER_KIND) -> int:
    """向听数，牌面入参版本（内部转计数）。"""
    return shanten_counts(_counts(tiles), melds, joker_kind)


# ---------------------------------------------------------------- 4) 番种
#
# 加番种只改这一节：往 FAN_TABLE 里塞一条 Fan，或者在 WinContext 上加一个判定属性。
# 结算顺序：按番值从大到小命中的先占位，被占位番种的 excludes 挡掉的不再计。

class WinContext:
    """一次胡牌的判定上下文。所有「牌型」判定都在这里算一次，番种只做读取。"""

    def __init__(self, tiles, melds=(), meld_types=(), joker_kind: int | None = JOKER_KIND,
                 zimo: bool = False, after_gang: bool = False, rob_gang: bool = False,
                 last_wall: bool = False, seat_wind: int = 0, round_wind: int = 0):
        self.tiles = tuple(tiles)
        self.melds = tuple(tuple(m) for m in melds)
        self.meld_types = tuple(meld_types)
        self.joker_kind = joker_kind
        self.zimo = bool(zimo)
        self.after_gang = bool(after_gang)
        self.rob_gang = bool(rob_gang)
        self.last_wall = bool(last_wall)
        self.seat_wind = int(seat_wind) % 4          # 0 东 / 1 南 / 2 西 / 3 北
        self.round_wind = int(round_wind) % 4

        real, jokers = _split_jokers(self.tiles, joker_kind)
        self.jokers = jokers
        meld_count = len(self.melds)

        # 门清：没有副露，或者副露全是暗杠
        self.concealed = all(t == MELD_ANGANG for t in self.meld_types)

        # 牌型（互不排斥，各自独立判一次）
        self.seven_pairs = meld_count == 0 and is_seven_pairs(self.tiles, joker_kind)
        self.all_pengs = _peng_shape(self.tiles, 4 - meld_count, joker_kind)

        # 花色：赖子不计花色，真牌 + 副露统一看
        all_real = list(real)
        for group in self.melds:
            all_real.extend(group)
        suits = {k // 9 for k in all_real if k < 27}
        has_honor = any(k >= 27 for k in all_real)
        self.pure_flush = len(suits) == 1 and not has_honor
        self.half_flush = len(suits) == 1 and has_honor
        self.quad = _has_quad(self.tiles, joker_kind)

        # 风刻：只数真牌（赖子不充作风刻），手牌 + 副露合计 >= 3 张
        wind_counts = Counter(k for k in all_real if HONOR_START <= k < HONOR_START + 4)
        self.seat_wind_ke = wind_counts.get(HONOR_START + self.seat_wind, 0) >= 3
        self.round_wind_ke = wind_counts.get(HONOR_START + self.round_wind, 0) >= 3


@dataclass(frozen=True)
class Fan:
    key: str
    name: str
    value: int
    check: Callable[[WinContext], bool]
    excludes: tuple[str, ...] = ()


FAN_TABLE: tuple[Fan, ...] = (
    Fan("qing_peng", "清一色碰碰胡", 6,
        lambda c: c.pure_flush and c.all_pengs,
        excludes=("qing_yi", "peng_peng", "ping_hu")),
    Fan("hao_hua_qi_dui", "豪华七对", 4,
        lambda c: c.seven_pairs and c.quad, excludes=("qi_dui", "ping_hu")),
    Fan("qing_yi", "清一色", 4, lambda c: c.pure_flush, excludes=("ping_hu",)),
    Fan("qi_dui", "七对", 3, lambda c: c.seven_pairs, excludes=("ping_hu",)),
    Fan("peng_peng", "碰碰胡", 2, lambda c: c.all_pengs, excludes=("ping_hu",)),
    Fan("hun_yi", "混一色", 2, lambda c: c.half_flush, excludes=("ping_hu",)),
    Fan("gang_kai", "杠上开花", 1, lambda c: c.zimo and c.after_gang),
    Fan("qiang_gang", "抢杠胡", 1, lambda c: c.rob_gang),
    Fan("hai_di", "海底捞月", 1, lambda c: c.zimo and c.last_wall),
    Fan("men_feng_ke", "门风刻", 1, lambda c: c.seat_wind_ke),
    Fan("quan_feng_ke", "圈风刻", 1, lambda c: c.round_wind_ke),
    Fan("men_qing", "门清", 1, lambda c: c.concealed),
    Fan("zi_mo", "自摸", 1, lambda c: c.zimo),
    Fan("ping_hu", "平胡", 1, lambda c: True),
)


def fan_of(ctx: WinContext, cap: int = DEFAULT_FAN_CAP) -> tuple[tuple[str, ...], int]:
    """算番：返回（命中的番种名, 总番数）。总番数封顶 cap。"""
    blocked: set[str] = set()
    names: list[str] = []
    total = 0
    for fan in FAN_TABLE:                      # 表已按番值从大到小排好
        if fan.key in blocked:
            continue
        if not fan.check(ctx):
            continue
        names.append(fan.name)
        total += fan.value
        blocked.update(fan.excludes)
    cap = max(1, int(cap))
    return tuple(names), min(total, cap)


def score_of(fan_total: int, cap: int = DEFAULT_FAN_CAP) -> int:
    """番 -> 分：1 番 1 分、2 番 2 分、3 番 4 分……封顶取 cap 那一档。"""
    fan = max(1, min(int(fan_total), max(1, int(cap))))
    return 2 ** (fan - 1)


# ---------------------------------------------------------------- 5) 状态

@dataclass(frozen=True)
class MahjongState:
    """不可变局面：手牌/副露/弃牌全是定长元组，step 返回新对象。"""

    tick: int
    hand_no: int
    max_hands: int
    max_ticks: int
    phase: str                                  # turn / claim / over
    wall: tuple[int, ...]                       # 136 张，已转到开牌位
    wall_transparent: tuple[bool, ...]          # 与 wall 一一对应：True 玻璃牌 / False 暗牌
    wall_pos: int                               # 下一张正常摸牌的位置
    wall_tail: int                              # 岭上牌指针（倒着走）
    wall_reserve: int                           # 尾部留张（低于它流局）
    dice: tuple[int, int]
    open_offset: int
    hands: tuple[tuple[int, ...], ...]          # 每家手牌（升序存）
    hand_transparent: tuple[tuple[bool, ...], ...]      # 与 hands 一一对应的透明标记
    melds: tuple[tuple[tuple[int, ...], ...], ...]      # 每家副露的牌组
    meld_transparent: tuple[tuple[tuple[bool, ...], ...], ...]  # 与 melds 一一对应
    meld_types: tuple[tuple[str, ...], ...]             # 与 melds 一一对应：peng/gang/angang
    meld_froms: tuple[tuple[int, ...], ...]    # 与 melds 一一对应：吃自哪家，暗杠=-1
    discards: tuple[tuple[int, ...], ...]       # 每家牌河
    discard_transparent: tuple[tuple[bool, ...], ...]   # 与 discards 一一对应
    discard_total: int                          # 全场累计出牌数，满 70 流局
    dealer: int
    winds: tuple[int, ...]                      # 每家门风：0 东 / 1 南 / 2 西 / 3 北（随庄位转）
    round_wind: int                             # 本盘圈风：hand_no % 4（东→南→西→北）
    dealer_rolls: tuple[tuple[int, int], ...]   # 第一盘定庄骰（四家各两颗），后续盘为空
    to_act: int                                 # -1 表示没人该出牌（claim 阶段）
    last_discard: tuple[int, int] | None        # (seat, kind)，claim 阶段的目标
    last_discard_transparent: bool              # 最近打出的那张是不是玻璃牌
    last_draw: tuple[int, int] | None           # (seat, kind)，刚摸到的牌（高亮用）
    last_draw_transparent: bool                 # 刚摸到的是玻璃牌还是暗牌
    last_draw_tail: bool                        # 刚摸的是岭上牌（杠上开花判定）
    last_draw_last: bool                        # 刚摸的是最后一张（海底判定）
    claim_seats: tuple[int, ...]                # 本 tick 可响应的座位（优先级顺序）
    claim_mode: str                             # discard（打牌）/ rob_gang（抢杠）
    scores: tuple[int, ...]                     # 累计分
    last_win: tuple | None                      # (seat, kind, from_seat, label, fans, fan)
    last_result: tuple | None                   # (hand_no, winners, label, deltas, fan_info)
    last_horses: tuple | None                   # 本盘买马明细（horse_of 字典的元组），流局为 None
    buy_horse: bool                             # 是否开启买马
    horse_count: int                            # 每次买马张数
    dice_dealer: bool                           # 第一盘是否摇骰定庄
    joker_kind: int | None                      # 赖子牌种，None 表示关掉
    fan_cap: int                                # 番数封顶
    gang_score: int                             # 杠立即结算：每家付几分
    last_gang: tuple | None                     # 最近一次杠：(seat, kind, mode, payer, points, deltas)
    gang_deltas: tuple[int, ...]                # 本盘杠分累计（四家）
    last_liuju: tuple | None                    # (听牌座位, 罚分 deltas)，仅 70 流局有值
    discard_limit: int                          # 全场出牌上限（0 关闭）
    liuju_noten_penalty: bool                   # 流局未听罚分
    meld_opaque: bool                           # 允许 :OPAQUE 用暗牌副露
    transparent_per_kind: int                   # 每种牌的玻璃牌张数
    rig: bool                                   # 发牌做局开关（原作增强，默认关）
    rig_types: tuple[str, ...]                  # 做局目标方向子集：hun_yi（混一色）/ qi_dui（七对）
    rig_floor_mix: int                          # 混一色方向地板：单门+字牌张数
    rig_floor_pair: int                         # 七对方向地板：对子数
    rig_budget: int                             # 每座最多对换几张（强度刻度，越大越强）
    rig_prob: float                             # 每盘触发做局的概率
    rig_seats: int                              # 每盘做局几座（1..4；少则更自然不易被看穿）
    dora: bool                                  # 宝牌开关（原作增强，默认关）
    dora_indicators: tuple[int, ...]            # 已翻开的宝牌指示牌（公开信息）
    last_dora: tuple | None                     # 本盘宝牌明细 (张数, 分数)
    dianpao_pay_all: bool                       # 点炮是否炮家包三家
    match_done: bool
    seed: int


class WaxiziMahjong:
    """瓦西子麻将（透明牌推倒胡）内核，固定四人。"""

    # --- 1) 开局 ---
    def init(self, seed: int, config: dict, seats: int) -> MahjongState:
        if seats != 4:
            raise ValueError(f"广东麻将是四人局，收到 seats={seats}")
        cfg = {
            "max_hands": int(config.get("max_hands", 4)),
            "max_ticks": int(config.get("max_ticks", 1500)),
            "wall_reserve": int(config.get("wall_reserve", 8)),
            "fan_cap": int(config.get("fan_cap", DEFAULT_FAN_CAP)),
            "gang_score": int(config.get("gang_score", GANG_SCORE_DEFAULT)),
            "joker": bool(config.get("joker", True)),
            "dianpao_pay_all": bool(config.get("dianpao_pay_all", False)),
            "buy_horse": bool(config.get("buy_horse", True)),
            "horse_count": int(config.get("horse_count", DEFAULT_HORSE_COUNT)),
            "dice_dealer": bool(config.get("dice_dealer", True)),
            "transparent_per_kind": int(config.get("transparent_per_kind", TRANSPARENT_PER_KIND_DEFAULT)),
            "discard_limit": int(config.get("discard_limit", DISCARD_LIMIT_DEFAULT)),
            "liuju_noten_penalty": bool(config.get("liuju_noten_penalty", True)),
            "meld_opaque": bool(config.get("meld_opaque", True)),
            "rig": bool(config.get("rig", False)),
            "rig_types": tuple(config.get("rig_types", RIG_TYPES_DEFAULT)),
            "rig_floor_mix": int(config.get("rig_floor_mix", RIG_FLOOR_MIX_DEFAULT)),
            "rig_floor_pair": int(config.get("rig_floor_pair", RIG_FLOOR_PAIR_DEFAULT)),
            "rig_budget": int(config.get("rig_budget", RIG_BUDGET_DEFAULT)),
            "rig_prob": float(config.get("rig_prob", RIG_PROB_DEFAULT)),
            "rig_seats": int(config.get("rig_seats", RIG_SEATS_DEFAULT)),
            "dora": bool(config.get("dora", False)),
        }
        if cfg["wall_reserve"] < 0:
            raise ValueError("wall_reserve 不能为负")
        if not 0 <= cfg["wall_reserve"] < WALL_SIZE - 53:
            raise ValueError("wall_reserve 太大，开局就流局了")
        if cfg["fan_cap"] < 1:
            raise ValueError("fan_cap 至少 1 番")
        if cfg["gang_score"] < 0:
            raise ValueError("gang_score 不能为负")
        if not 0 <= cfg["horse_count"] <= 8:
            raise ValueError("horse_count 应在 0..8")
        if not 0 <= cfg["transparent_per_kind"] <= COPIES:
            raise ValueError("transparent_per_kind 应在 0..4")
        if cfg["discard_limit"] < 0:
            raise ValueError("discard_limit 不能为负")
        if cfg["rig_floor_mix"] < 0 or cfg["rig_floor_pair"] < 0:
            raise ValueError("做局地板不能为负")
        if cfg["rig_budget"] < 0:
            raise ValueError("rig_budget 不能为负")
        if not 0.0 <= cfg["rig_prob"] <= 1.0:
            raise ValueError("rig_prob 应在 0..1")
        if not 1 <= cfg["rig_seats"] <= 4:
            raise ValueError("rig_seats 应在 1..4")
        base = MahjongState(
            tick=0, hand_no=0,
            max_hands=max(1, cfg["max_hands"]), max_ticks=max(1, cfg["max_ticks"]),
            phase=PHASE_TURN,
            wall=(), wall_transparent=(), wall_pos=0, wall_tail=WALL_SIZE - 1,
            wall_reserve=cfg["wall_reserve"],
            dice=(1, 1), open_offset=0,
            hands=tuple(() for _ in range(4)),
            hand_transparent=tuple(() for _ in range(4)),
            melds=tuple(() for _ in range(4)),
            meld_transparent=tuple(() for _ in range(4)),
            meld_types=tuple(() for _ in range(4)),
            meld_froms=tuple(() for _ in range(4)),
            discards=tuple(() for _ in range(4)),
            discard_transparent=tuple(() for _ in range(4)),
            discard_total=0,
            dealer=3,                            # 第一盘由 _next_hand 定庄（摇骰或固定 0 号庄）
            winds=(3, 0, 1, 2), round_wind=0, dealer_rolls=(),
            to_act=0,
            last_discard=None, last_discard_transparent=True,
            last_draw=None, last_draw_transparent=True,
            last_draw_tail=False, last_draw_last=False,
            claim_seats=(), claim_mode="",
            scores=tuple(0 for _ in range(4)),
            last_win=None, last_result=None, last_horses=None,
            buy_horse=cfg["buy_horse"], horse_count=cfg["horse_count"],
            dice_dealer=cfg["dice_dealer"],
            joker_kind=JOKER_KIND if cfg["joker"] else None,
            fan_cap=cfg["fan_cap"], gang_score=cfg["gang_score"],
            last_gang=None, gang_deltas=(0, 0, 0, 0), last_liuju=None,
            discard_limit=cfg["discard_limit"],
            liuju_noten_penalty=cfg["liuju_noten_penalty"],
            meld_opaque=cfg["meld_opaque"],
            transparent_per_kind=cfg["transparent_per_kind"],
            rig=cfg["rig"], rig_types=cfg["rig_types"],
            rig_floor_mix=cfg["rig_floor_mix"], rig_floor_pair=cfg["rig_floor_pair"],
            rig_budget=cfg["rig_budget"], rig_prob=cfg["rig_prob"], rig_seats=cfg["rig_seats"],
            dora=cfg["dora"], dora_indicators=(), last_dora=None,
            dianpao_pay_all=cfg["dianpao_pay_all"],
            match_done=False, seed=int(seed),
        )
        return self._next_hand(base, 0)

    # --- 2) 观察 ---
    def observe(self, state: MahjongState, seat: int) -> dict:
        if not 0 <= seat < 4:
            seat = 0
        legal = self._legal(state, seat)
        your_turn = legal != [STAY]
        hand = list(state.hands[seat])
        jk = state.joker_kind
        players = []
        for i in range(4):
            melds = [
                {"type": t, "tiles": [tile_str(k) for k in group],
                 "transparent": list(flags), "view": masked_view(group, flags),
                 "from": f}
                for group, flags, t, f in zip(state.melds[i], state.meld_transparent[i],
                                              state.meld_types[i], state.meld_froms[i])
            ]
            glass = Counter(k for k, t in zip(state.hands[i], state.hand_transparent[i]) if t)
            open_tiles = [tile_str(k) for k in sorted(glass) for _ in range(glass[k])]
            opaque = len(state.hands[i]) - sum(glass.values())
            # 合并展示视图：明牌按系统牌序升序，暗牌牌面未知只能用 ? 占位、排在明牌之后
            hand_view = open_tiles + [HIDDEN_MARK] * opaque
            river_view = [
                {"tile": tile_str(k), "transparent": bool(flag)}
                for k, flag in zip(state.discards[i], state.discard_transparent[i])
            ]
            players.append({
                "seat": i,
                "hand_count": len(state.hands[i]),
                "hand_view": hand_view,
                "open_tiles": open_tiles,
                "open_counts": {tile_str(k): n for k, n in sorted(glass.items())},
                "opaque_count": opaque,
                "melds": melds,
                "discards": [tile_str(k) for k in state.discards[i]],
                "discards_transparent": list(state.discard_transparent[i]),
                "river_view": river_view,
                "score": state.scores[i],
                "dealer": i == state.dealer,
                "wind": WIND_NAMES[state.winds[i]],
                "ready": self._is_ready(state, i),
            })
        horses = [dict(h) for h in state.last_horses] if state.last_horses else []
        horse_points = sum(int(h.get("points", 0)) for h in horses)
        last_result = None
        if state.last_result is not None:
            hno, winners, label, deltas, fan_info = state.last_result
            fans = ()
            fan_total = 0
            if fan_info:
                _wseat, fan_total, fans = fan_info
            last_result = {
                "hand_no": hno,
                "winners": list(winners),
                "label": label,
                "deltas": list(deltas),
                "fan": fan_total,
                "fans": list(fans),
                "horses": horses,
                "horse_points": horse_points,
                "horse_gain": horse_points * 3,
                "dora": (state.last_dora[0] if state.last_dora else 0),
                "dora_points": (state.last_dora[1] if state.last_dora else 0),
                "gang_deltas": list(state.gang_deltas),
                "liuju": (
                    {"ready": list(state.last_liuju[0]), "deltas": list(state.last_liuju[1])}
                    if state.last_liuju is not None else None
                ),
            }
        last_discard = None
        if state.last_discard is not None:
            last_discard = {
                "seat": state.last_discard[0],
                "tile": tile_str(state.last_discard[1]),
                "transparent": state.last_discard_transparent,
            }
        last_win = None
        if state.last_win is not None:
            wseat, kind, from_seat, label, fans, fan_total = state.last_win
            last_win = {
                "seat": wseat,
                "tile": tile_str(kind) if isinstance(kind, int) else "",
                "from": from_seat,
                "label": label,
                "fans": list(fans or ()),
                "fan": fan_total or 0,
            }
        last_gang = None
        if state.last_gang is not None:
            gseat, gkind, gmode, gpayer, gpts, gdeltas = state.last_gang
            last_gang = {
                "seat": gseat,
                "tile": tile_str(gkind),
                "mode": gmode,
                "label": GANG_LABEL.get(gmode, gmode),
                "payer": gpayer,                 # -1 表示三家各付
                "points": gpts,
                "deltas": list(gdeltas),
            }
        visible = {
            "phase": state.phase,
            "hand_no": state.hand_no,
            "max_hands": state.max_hands,
            "dice": list(state.dice),
            "open_offset": state.open_offset,
            "wall_left": self.wall_left(state),
            "wall_reserve": state.wall_reserve,
            "dealer": state.dealer,
            "winds": [WIND_NAMES[w] for w in state.winds],
            "round_wind": WIND_NAMES[state.round_wind],
            "dealer_rolls": [
                {"seat": i, "dice": [a, b], "total": a + b}
                for i, (a, b) in enumerate(state.dealer_rolls)
            ],
            "buy_horse": state.buy_horse,
            "horse_count": state.horse_count,
            "to_act": state.to_act,
            "turn": state.to_act,
            "claim_seats": list(state.claim_seats),
            "claim_mode": state.claim_mode,
            "last_discard": last_discard,
            "last_draw": (
                {"seat": state.last_draw[0],
                 "tile": tile_str(state.last_draw[1])
                 if state.last_draw[0] == seat or state.last_draw_transparent else "",
                 "hidden": state.last_draw[0] != seat and not state.last_draw_transparent,
                 "transparent": state.last_draw_transparent,
                 "tail": state.last_draw_tail}
                if state.last_draw else None
            ),
            "last_win": last_win,
            "players": players,
            "last_result": last_result,
            "joker": tile_str(jk) if jk is not None else "",
            "joker_name": JOKER_NAME if jk is not None else "",
            "fan_cap": state.fan_cap,
            "gang_score": state.gang_score,
            "last_gang": last_gang,
            "gang_deltas": list(state.gang_deltas),
            "transparent_per_kind": state.transparent_per_kind,
            "discard_total": state.discard_total,
            "discard_limit": state.discard_limit,
            "last_liuju": (
                {"ready": list(state.last_liuju[0]), "deltas": list(state.last_liuju[1])}
                if state.last_liuju is not None else None
            ),
            "dora": state.dora,
            "dora_indicators": [tile_str(k) for k in state.dora_indicators],
            "dora_kinds": [tile_str(k) for k in dora_kinds(state.dora_indicators)],
            "match_done": state.match_done,
            "size": 0,
            "food": [],
        }
        pairs = sorted(zip(hand, state.hand_transparent[seat]), key=lambda p: p[0])
        return {
            "tick": state.tick,
            "you": {
                "seat": seat,
                "hand": [tile_str(k) for k, _ in pairs],
                "hand_transparent": [bool(t) for _, t in pairs],
                "opaque_count": sum(1 for _, t in pairs if not t),
                "melds": [
                    {"type": t, "tiles": [tile_str(k) for k in group],
                     "transparent": list(flags), "from": f}
                    for group, flags, t, f in zip(state.melds[seat], state.meld_transparent[seat],
                                                  state.meld_types[seat], state.meld_froms[seat])
                ],
                "draw": (
                    tile_str(state.last_draw[1])
                    if state.last_draw is not None and state.last_draw[0] == seat else ""
                ),
                "your_turn": your_turn,
                "can_win": HU in legal,
                "waiting": [tile_str(k) for k in
                            waiting_tiles(tuple(hand), len(state.melds[seat]), jk)],
                "shanten": shanten_counts(_counts(hand), len(state.melds[seat]), jk),
                "joker": tile_str(jk) if jk is not None else "",
                "jokers": hand.count(jk) if jk is not None else 0,
                "score": state.scores[seat],
                "wind": WIND_NAMES[state.winds[seat]],
            },
            "visible": visible,
            "legal_actions": legal,
        }

    # --- 2b) 观战全局明牌帧 ---
    def spectate(self, state: MahjongState) -> dict:
        """观众视角：四家手牌全亮（明牌），其余字段与 observe 的 visible 同形。

        平台观众 WS / 回放用这个；座位玩家与 Agent 仍走 observe() 的遮蔽视角。
        players[i] 额外带 hand / draw / waiting / shanten，沙盘据此把四家牌面翻开。
        """
        obs = self.observe(state, 0)
        visible = dict(obs["visible"])
        visible["spectator"] = True
        players = []
        for i, p in enumerate(visible.get("players") or []):
            hand = tuple(state.hands[i])
            jk = state.joker_kind
            row = dict(p)
            spairs = sorted(zip(hand, state.hand_transparent[i]), key=lambda p: p[0])
            row["hand"] = [tile_str(k) for k, _ in spairs]
            row["hand_transparent"] = [bool(t) for _, t in spairs]
            row["draw"] = (
                tile_str(state.last_draw[1])
                if state.last_draw is not None and state.last_draw[0] == i else ""
            )
            row["waiting"] = [tile_str(k) for k in waiting_tiles(hand, len(state.melds[i]), jk)]
            row["shanten"] = shanten_counts(_counts(hand), len(state.melds[i]), jk)
            row["jokers"] = hand.count(jk) if jk is not None else 0
            players.append(row)
        visible["players"] = players
        if state.last_draw is not None:
            visible["last_draw"] = {
                "seat": state.last_draw[0],
                "tile": tile_str(state.last_draw[1]),
                "hidden": False,
                "transparent": state.last_draw_transparent,
                "tail": state.last_draw_tail,
            }
        return {"tick": state.tick, "visible": visible}

    # --- 3) 推进一步 ---
    def step(self, state: MahjongState, actions: list[dict]) -> MahjongState:
        if state.match_done:
            return state
        if state.tick >= state.max_ticks:
            return replace(state, phase=PHASE_OVER, match_done=True, to_act=-1,
                           last_result=(state.hand_no, (), "timeout", [0, 0, 0, 0], None))
        if state.phase == PHASE_OVER:
            return self._next_hand(state, state.hand_no + 1)
        if state.phase == PHASE_CLAIM:
            return self._resolve_claim(state, actions)
        return self._apply_turn(state, state.to_act, self._pick(state, state.to_act, actions))

    # --- 4) 结算 ---
    def result(self, state: MahjongState) -> dict:
        scores = list(state.scores)
        best = max(scores) if scores else 0
        top = [i for i, s in enumerate(scores) if s == best]
        if len(top) > 1:
            outcome = "draw"
        elif top and top[0] == 0:
            outcome = "win"
        else:
            outcome = "loss"
        return {"scores": scores, "outcome": outcome}

    # --- 5) 终局 ---
    def is_terminal(self, state: MahjongState) -> bool:
        return state.match_done

    # --- 6) 指纹 ---
    def hash(self, state: MahjongState) -> str:
        payload = (
            state.tick, state.hand_no, state.phase, state.wall_pos, state.wall_tail,
            state.hands, state.hand_transparent,
            state.melds, state.meld_transparent, state.meld_types,
            state.discards, state.discard_transparent, state.discard_total, state.dealer,
            state.winds, state.round_wind, state.dealer_rolls,
            state.wall_transparent,
            state.to_act, state.last_discard, state.last_discard_transparent,
            state.last_draw, state.last_draw_transparent,
            state.last_draw_tail, state.last_draw_last,
            state.claim_seats, state.claim_mode, state.joker_kind, state.fan_cap,
            state.scores, state.last_win, state.last_result, state.last_horses,
            state.dora_indicators, state.last_dora,
            state.buy_horse, state.horse_count, state.dice_dealer, state.match_done,
        )
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # --- 牌墙 ----------------------------------------------------------
    def wall_left(self, state: MahjongState) -> int:
        """还能摸几张（扣掉尾部保留，不含岭上牌）。"""
        return max(0, state.wall_tail - state.wall_pos + 1 - state.wall_reserve)

    def _is_ready(self, state: MahjongState, seat: int) -> bool:
        """是否听牌（只做展示，不参与判定）。"""
        hand = state.hands[seat]
        if len(hand) % 3 != 1:
            return False
        return bool(waiting_tiles(tuple(hand), len(state.melds[seat]), state.joker_kind))

    # --- 合法动作 ------------------------------------------------------
    def _legal(self, state: MahjongState, seat: int) -> list[str]:
        if state.match_done or state.phase == PHASE_OVER:
            return [STAY]
        if state.phase == PHASE_TURN:
            if seat != state.to_act:
                return [STAY]
            return self._legal_turn(state, seat)
        if state.phase == PHASE_CLAIM:
            if seat not in state.claim_seats:
                return [STAY]
            return self._legal_claim(state, seat)
        return [STAY]

    def _legal_turn(self, state: MahjongState, seat: int) -> list[str]:
        hand = state.hands[seat]
        jk = state.joker_kind
        out: list[str] = []
        melds = len(state.melds[seat])
        if is_winning(tuple(hand), melds, jk):
            out.append(HU)
        for kind in sorted(set(hand)):
            out.append("DISCARD:" + tile_str(kind))
            if not all(state.hand_transparent[seat][i]
                       for i, k in enumerate(hand) if k == kind):
                out.append("DISCARD:" + tile_str(kind) + OPAQUE_SUFFIX)
        cnt = Counter(hand)
        for kind, n in sorted(cnt.items()):
            if n == 4 and kind != jk:            # 赖子不能杠
                out.append("GANG:" + tile_str(kind))
        for kind, _n in sorted(cnt.items()):
            for group, mtype in zip(state.melds[seat], state.meld_types[seat]):
                if mtype == MELD_PENG and group[0] == kind:
                    out.append("BUGANG:" + tile_str(kind))
                    break
        return out or [STAY]

    def _legal_claim(self, state: MahjongState, seat: int) -> list[str]:
        kind = state.last_discard[1]
        hand = state.hands[seat]
        jk = state.joker_kind
        out: list[str] = []
        if is_winning(tuple(hand) + (kind,), len(state.melds[seat]), jk):
            out.append(HU)
        if state.claim_mode == CLAIM_ROB_GANG:
            # 抢杠只能胡，不能碰/杠
            out.append(PASS)
            return out
        if kind != jk:
            n = hand.count(kind)                 # 碰杠只认真牌，赖子不充数
            if n >= 3:
                out.append(GANG)
                if state.meld_opaque and any(
                        not state.hand_transparent[seat][i]
                        for i, k in enumerate(hand) if k == kind):
                    out.append(GANG + OPAQUE_SUFFIX)
            if n >= 2:
                out.append(PENG)
                if state.meld_opaque and any(
                        not state.hand_transparent[seat][i]
                        for i, k in enumerate(hand) if k == kind):
                    out.append(PENG + OPAQUE_SUFFIX)
        out.append(PASS)
        return out

    @staticmethod
    def _pick(state: MahjongState, seat: int, actions: list[dict]) -> str | None:
        """从这一 tick 的动作数组里取本座提交的动作名。"""
        act = actions[seat] if 0 <= seat < len(actions) else None
        name = act.get("action") if isinstance(act, dict) else None
        return name if isinstance(name, str) else None

    def _fallback(self, state: MahjongState, seat: int) -> str:
        """非法/缺失动作兜底：能胡就胡，否则打最右（最大）一张。"""
        legal = self._legal(state, seat)
        if HU in legal:
            return HU
        for name in legal:
            if name.startswith("DISCARD:"):
                return name
        return STAY

    # --- 出牌方动作 ----------------------------------------------------
    def _apply_turn(self, state: MahjongState, seat: int, name: str | None) -> MahjongState:
        legal = self._legal_turn(state, seat) if state.phase == PHASE_TURN else [STAY]
        if name not in legal:
            name = self._fallback(state, seat)
            if name not in legal:
                return replace(state, tick=state.tick + 1)
        if name == HU:
            # 自摸那张就是刚摸到的牌，记下来给结算帧显示
            kind = state.last_draw[1] if state.last_draw is not None and state.last_draw[0] == seat else None
            return self._finish(state, winner=seat, kind=kind, from_seat=seat, label="zimo",
                                zimo=True, after_gang=state.last_draw_tail,
                                last_wall=state.last_draw_last)
        if name.startswith("DISCARD:"):
            raw = name.split(":", 1)[1]
            want_opaque = raw.endswith(OPAQUE_SUFFIX)
            if want_opaque:
                raw = raw[:-len(OPAQUE_SUFFIX)]
            kind = parse_tile(raw)
            return self._discard(state, seat, kind, want_transparent=not want_opaque)
        if name.startswith("GANG:"):
            kind = parse_tile(name.split(":", 1)[1])
            return self._concealed_gang(state, seat, kind)
        if name.startswith("BUGANG:"):
            kind = parse_tile(name.split(":", 1)[1])
            return self._added_gang(state, seat, kind)
        return replace(state, tick=state.tick + 1)

    def _discard(self, state: MahjongState, seat: int, kind: int,
                 want_transparent: bool = True) -> MahjongState:
        taken = self._take_kind(state.hands[seat], state.hand_transparent[seat],
                                kind, want_transparent)
        if taken is None:
            return replace(state, tick=state.tick + 1)
        hand, flags, tflag = taken
        hands, hand_flags = self._put_back(state, seat, hand, flags)
        discards = [list(d) for d in state.discards]
        discard_flags = [list(f) for f in state.discard_transparent]
        discards[seat].append(kind)
        discard_flags[seat].append(tflag)
        total = state.discard_total + 1
        nxt = replace(
            state,
            tick=state.tick + 1,
            hands=hands, hand_transparent=hand_flags,
            discards=tuple(tuple(d) for d in discards),
            discard_transparent=tuple(tuple(f) for f in discard_flags),
            discard_total=total,
            last_discard=(seat, kind), last_discard_transparent=tflag,
            last_draw=None, last_draw_transparent=True,
            last_draw_tail=False, last_draw_last=False,
            to_act=-1,
        )
        # 第 70 张打出即流局：本张不进响应，谁也碰不了胡不了
        if state.discard_limit and total >= state.discard_limit:
            return self._finish(nxt, winner=None, kind=None, from_seat=-1, label="liuju")
        claimers = self._claimers(nxt, seat, kind)
        if claimers:
            return replace(nxt, phase=PHASE_CLAIM, claim_seats=claimers,
                           claim_mode=CLAIM_DISCARD)
        return self._draw(nxt, (seat + 1) % 4)

    def _claimers(self, state: MahjongState, from_seat: int, kind: int) -> tuple[int, ...]:
        if kind == state.joker_kind:
            return ()                            # 打出的赖子没人要
        out = []
        for k in range(1, 4):
            s = (from_seat + k) % 4
            hand = state.hands[s]
            n = hand.count(kind)
            if is_winning(tuple(hand) + (kind,), len(state.melds[s]), state.joker_kind) or n >= 2:
                out.append(s)
        return tuple(out)

    def _settle_gang(self, state: MahjongState, seat: int, kind: int,
                     mode: str, payer: int = -1) -> MahjongState:
        """杠立即结算：明杠由被杠者独付，暗杠/补杠由另外三家各付。

        杠分当场进 scores，另记本盘 gang_deltas 供结算帧核账；点数零和，
        不参与番种、不吃 fan_cap。payer=-1 表示三家各付。
        """
        pts = int(state.gang_score)
        deltas = [0, 0, 0, 0]
        if pts > 0:
            if 0 <= payer < 4 and payer != seat:
                deltas[payer] -= pts
                deltas[seat] += pts
            else:
                for i in range(4):
                    if i != seat:
                        deltas[i] -= pts
                        deltas[seat] += pts
        nxt = replace(
            state,
            scores=tuple(state.scores[i] + deltas[i] for i in range(4)),
            gang_deltas=tuple(state.gang_deltas[i] + deltas[i] for i in range(4)),
            last_gang=(seat, kind, mode, payer, pts, tuple(deltas)),
        )
        return self._flip_dora(nxt, 1) if nxt.dora else nxt

    def _concealed_gang(self, state: MahjongState, seat: int, kind: int) -> MahjongState:
        hand = list(state.hands[seat])
        flags = list(state.hand_transparent[seat])
        if kind == state.joker_kind or hand.count(kind) < 4:
            return replace(state, tick=state.tick + 1)
        idxs = [i for i, k in enumerate(hand) if k == kind][:4]
        gflags = tuple(flags[i] for i in idxs)
        for i in sorted(idxs, reverse=True):
            hand.pop(i)
            flags.pop(i)
        nxt = self._add_meld(state, seat, (kind, kind, kind, kind), MELD_ANGANG,
                             flags=gflags)
        hs, fs = self._put_back(nxt, seat, hand, flags)
        nxt = replace(nxt, hands=hs, hand_transparent=fs,
                      last_discard=None, last_draw=None,
                      last_draw_tail=False, last_draw_last=False)
        nxt = self._settle_gang(nxt, seat, kind, MELD_ANGANG)
        nxt = self._draw(nxt, seat, from_tail=True)
        return replace(nxt, to_act=seat) if nxt.phase == PHASE_TURN else nxt

    def _added_gang(self, state: MahjongState, seat: int, kind: int) -> MahjongState:
        hand = list(state.hands[seat])
        flags = list(state.hand_transparent[seat])
        taken = self._take_kind(hand, flags, kind, True)
        if taken is None:
            return replace(state, tick=state.tick + 1)
        hand, flags, tflag = taken
        groups = [list(g) for g in state.melds[seat]]
        gflags = [list(f) for f in state.meld_transparent[seat]]
        types = list(state.meld_types[seat])
        idx = next((i for i, (g, t) in enumerate(zip(groups, types))
                    if t == MELD_PENG and g[0] == kind), -1)
        if idx < 0:
            return replace(state, tick=state.tick + 1)
        groups[idx] = groups[idx] + [kind]
        gflags[idx] = gflags[idx] + [tflag]
        types[idx] = MELD_GANG
        hs, fs = _sort_hand_marked(hand, flags) if hand else ((), ())
        nxt = replace(
            state, tick=state.tick + 1,
            hands=self._set(state.hands, seat, hs),
            hand_transparent=self._set(state.hand_transparent, seat, fs),
            melds=self._set(state.melds, seat, tuple(tuple(g) for g in groups)),
            meld_transparent=self._set(state.meld_transparent, seat,
                                       tuple(tuple(f) for f in gflags)),
            meld_types=self._set(state.meld_types, seat, tuple(types)),
            last_discard=None, last_draw=None,
            last_draw_tail=False, last_draw_last=False,
            to_act=-1,
        )
        # 补杠当场收三家各 1 分；即便随后被抢杠胡，这笔杠分也不退
        nxt = self._settle_gang(nxt, seat, kind, GANG_BUGANG)
        # 补杠先给别家抢杠的机会
        robbers = tuple(
            s for s in range(4)
            if s != seat and is_winning(tuple(nxt.hands[s]) + (kind,),
                                        len(nxt.melds[s]), nxt.joker_kind)
        )
        if robbers:
            return replace(nxt, phase=PHASE_CLAIM, claim_seats=robbers,
                           last_discard=(seat, kind), claim_mode=CLAIM_ROB_GANG)
        nxt = self._draw(nxt, seat, from_tail=True)
        return replace(nxt, to_act=seat) if nxt.phase == PHASE_TURN else nxt

    # --- 响应方动作 ----------------------------------------------------
    def _resolve_claim(self, state: MahjongState, actions: list[dict]) -> MahjongState:
        """一次 tick 收走所有座位的响应，按 胡 > 杠 > 碰 的优先级判给一家。"""
        for wanted in (HU, GANG, PENG):
            for seat in state.claim_seats:
                legal = self._legal_claim(state, seat)
                if wanted not in legal:
                    continue
                picked = self._pick(state, seat, actions)
                if picked in (wanted, wanted + OPAQUE_SUFFIX) and picked in legal:
                    return self._apply_claim(state, seat, picked)
        if state.claim_mode == CLAIM_ROB_GANG:
            # 没人抢杠：补杠者继续摸岭上牌
            gangger = state.last_discard[0] if state.last_discard else state.to_act
            nxt = replace(state, phase=PHASE_TURN, claim_seats=(), last_discard=None,
                          claim_mode="", to_act=gangger)
            nxt = self._draw(nxt, gangger, from_tail=True)
            return replace(nxt, to_act=gangger) if nxt.phase == PHASE_TURN else nxt
        # 无人要：出牌者的下家摸牌
        from_seat = state.last_discard[0] if state.last_discard else state.to_act
        nxt = replace(state, phase=PHASE_TURN, claim_seats=(), last_discard=None,
                      claim_mode="", to_act=(from_seat + 1) % 4)
        return self._draw(nxt, (from_seat + 1) % 4)

    def _apply_claim(self, state: MahjongState, seat: int, name: str) -> MahjongState:
        from_seat, kind = state.last_discard
        rob = state.claim_mode == CLAIM_ROB_GANG
        if name == HU:
            return self._finish(state, winner=seat, kind=kind, from_seat=from_seat,
                                label="qianggang" if rob else "dianpao",
                                zimo=False, rob_gang=rob)
        want_opaque = name.endswith(OPAQUE_SUFFIX)
        base = name[:-len(OPAQUE_SUFFIX)] if want_opaque else name
        want_transparent = not want_opaque
        hand = list(state.hands[seat])
        flags = list(state.hand_transparent[seat])
        need = 3 if base == GANG else 2
        if hand.count(kind) < need:
            return replace(state, tick=state.tick + 1)
        taken_flags = []
        for _ in range(need):
            taken = self._take_kind(hand, flags, kind, want_transparent)
            hand, flags, tf = taken
            taken_flags.append(tf)
        meld_flags = tuple([state.last_discard_transparent] + taken_flags)
        hs, fs = _sort_hand_marked(hand, flags) if hand else ((), ())
        if base == GANG:
            nxt = self._add_meld(state, seat, (kind, kind, kind, kind), MELD_GANG,
                                 from_seat, flags=meld_flags)
            nxt = replace(nxt, tick=nxt.tick + 1,
                          hands=self._set(nxt.hands, seat, hs),
                          hand_transparent=self._set(nxt.hand_transparent, seat, fs),
                          phase=PHASE_TURN, claim_seats=(), claim_mode="",
                          last_discard=None, to_act=seat)
            nxt = self._settle_gang(nxt, seat, kind, MELD_GANG, payer=from_seat)
            nxt = self._draw(nxt, seat, from_tail=True)
            return replace(nxt, to_act=seat) if nxt.phase == PHASE_TURN else nxt
        # PENG
        nxt = self._add_meld(state, seat, (kind, kind, kind), MELD_PENG,
                             from_seat, flags=meld_flags)
        return replace(nxt, tick=nxt.tick + 1,
                       hands=self._set(nxt.hands, seat, hs),
                       hand_transparent=self._set(nxt.hand_transparent, seat, fs),
                       phase=PHASE_TURN, claim_seats=(), claim_mode="", last_discard=None,
                       last_draw=None, last_draw_transparent=True,
                       last_draw_tail=False, last_draw_last=False,
                       to_act=seat)

    # --- 摸牌 ----------------------------------------------------------
    def _draw(self, state: MahjongState, seat: int, from_tail: bool = False) -> MahjongState:
        if from_tail:
            if state.wall_tail <= state.wall_pos + state.wall_reserve:
                return self._finish(state, winner=None, kind=None, from_seat=-1, label="liuju")
            kind, tail = draw_from_tail(state.wall, state.wall_tail)
            tflag = state.wall_transparent[state.wall_tail]
            nxt = replace(state, wall_tail=tail)
            is_last = tail <= nxt.wall_pos + nxt.wall_reserve
        else:
            if self.wall_left(state) <= 0:
                return self._finish(state, winner=None, kind=None, from_seat=-1, label="liuju")
            kind, pos = draw_from_wall(state.wall, state.wall_pos)
            tflag = state.wall_transparent[state.wall_pos]
            nxt = replace(state, wall_pos=pos)
            is_last = self.wall_left(nxt) <= 0
        hs, fs = _sort_hand_marked(
            list(nxt.hands[seat]) + [kind], list(nxt.hand_transparent[seat]) + [tflag])
        return replace(
            nxt, tick=nxt.tick + 1,
            hands=self._set(nxt.hands, seat, hs),
            hand_transparent=self._set(nxt.hand_transparent, seat, fs),
            phase=PHASE_TURN, to_act=seat, claim_seats=(), claim_mode="",
            last_draw=(seat, kind), last_draw_transparent=tflag,
            last_draw_tail=from_tail, last_draw_last=is_last,
        )

    # --- 结算与开新盘 --------------------------------------------------
    def _finish(self, state: MahjongState, winner: int | None, kind: int | None,
                from_seat: int, label: str, zimo: bool = False,
                after_gang: bool = False, rob_gang: bool = False,
                last_wall: bool = False) -> MahjongState:
        scores = list(state.scores)
        deltas = [0, 0, 0, 0]
        winners: tuple[int, ...] = ()
        fans: tuple[str, ...] = ()
        fan_total = 0
        horses: tuple = ()
        last_dora = None
        if winner is not None:
            winners = (winner,)
            ctx = WinContext(
                tiles=(tuple(state.hands[winner]) + (kind,)) if isinstance(kind, int) and not zimo
                else tuple(state.hands[winner]),
                melds=state.melds[winner],
                meld_types=state.meld_types[winner],
                joker_kind=state.joker_kind,
                zimo=zimo,
                after_gang=after_gang,
                rob_gang=rob_gang,
                last_wall=last_wall,
                seat_wind=state.winds[winner],
                round_wind=state.round_wind,
            )
            fans, fan_total = fan_of(ctx, state.fan_cap)
            pts = score_of(fan_total, state.fan_cap)
            if zimo:
                for i in range(4):
                    if i == winner:
                        continue
                    deltas[i] -= pts
                    deltas[winner] += pts
            else:
                pay = pts * 3 if state.dianpao_pay_all else pts
                deltas[from_seat] -= pay
                deltas[winner] += pay
            # 买马：胡牌后从牌墙尾部取马；每 1 分三家各付 1 分、胡牌者收三家
            if state.buy_horse and state.horse_count > 0:
                drawn = self._draw_horses(state)
                if drawn:
                    horses = tuple(horse_of(k, winner, 4) for k in drawn)
                    for h in horses:
                        hp = int(h.get("points", 0))
                        if hp <= 0:
                            continue
                        for i in range(4):
                            if i == winner:
                                continue
                            deltas[i] -= hp
                            deltas[winner] += hp
            # 宝牌：每张 +DORA_POINT 分，三家各付；不吃番、不买马、无里宝
            if state.dora and state.dora_indicators:
                dk = set(dora_kinds(state.dora_indicators))
                all_tiles = list(ctx.tiles) + [t for grp in state.melds[winner] for t in grp]
                dora_count = sum(1 for t in all_tiles if t in dk)
                dora_points = dora_count * DORA_POINT
                if dora_points:
                    for i in range(4):
                        if i == winner:
                            continue
                        deltas[i] -= dora_points
                        deltas[winner] += dora_points
                    last_dora = (dora_count, dora_points)
            for i in range(4):
                scores[i] += deltas[i]
        else:
            if label == "liuju" and state.liuju_noten_penalty:
                ready = tuple(i for i in range(4) if self._is_ready(state, i))
                if ready:
                    pot = 4 - len(ready)
                    base, rem = divmod(pot, len(ready))
                    for i in range(4):
                        if i not in ready:
                            deltas[i] -= 1
                    for idx, s in enumerate(ready):
                        deltas[s] += base + (1 if idx < rem else 0)
                    for i in range(4):
                        scores[i] += deltas[i]
        last_liuju = None
        if winner is None and label == "liuju" and any(deltas):
            last_liuju = (tuple(i for i in range(4)
                                if self._is_ready(state, i)), tuple(deltas))
        last_win = ((winner, kind, from_seat, label, fans, fan_total)
                    if winner is not None else None)
        done = (state.hand_no + 1) >= state.max_hands
        return replace(
            state,
            tick=state.tick + 1,
            scores=tuple(scores),
            phase=PHASE_OVER,
            to_act=-1,
            claim_seats=(),
            claim_mode="",
            last_discard=None,
            last_draw=None,
            last_draw_tail=False,
            last_draw_last=False,
            last_win=last_win,
            last_result=(state.hand_no, winners, label, deltas,
                         (winner, fan_total, fans) if winner is not None else None),
            last_horses=horses or None,
            last_dora=last_dora,
            last_liuju=last_liuju,
            match_done=done,
        )

    def _draw_horses(self, state: MahjongState) -> list[int]:
        """从牌墙尾部倒着取马牌（不动牌墙指针）；剩余不足 horse_count 就取剩下的。"""
        lo = state.wall_pos
        tail = state.wall_tail
        avail = tail - lo + 1
        n = min(state.horse_count, max(0, avail))
        return [state.wall[tail - i] for i in range(n)]

    def _flip_dora(self, state: MahjongState, n: int = 1) -> MahjongState:
        """翻开 n 张宝牌指示牌：从牌墙尾部死墙取（消耗 wall_tail，不动正常摸牌位）。

        宝牌指示牌是公开信息；每翻一张，wall_tail 下移一张（死墙少一张可岭上/买马）。
        dora 关时不生效。
        """
        if not state.dora:
            return state
        tail = state.wall_tail
        inds = list(state.dora_indicators)
        for _ in range(n):
            if tail <= state.wall_pos:
                break
            inds.append(state.wall[tail])
            tail -= 1
        if tail == state.wall_tail:
            return state
        return replace(state, wall_tail=tail, dora_indicators=tuple(inds))

    def _next_hand(self, state: MahjongState, hand_no: int) -> MahjongState:
        """开新盘：洗牌、定庄（首盘摇骰）、摇开牌骰、排风位、发牌、庄家摸第 14 张。"""
        if hand_no >= state.max_hands:
            return replace(state, match_done=True, phase=PHASE_OVER, to_act=-1)
        rng = random.Random((state.seed * 1_000_003) ^ (hand_no * 7919) ^ 0x4D4A)
        wall = build_wall(rng)
        wall_flags = assign_transparency(rng, wall, state.transparent_per_kind)
        dealer_rolls: tuple = ()
        if hand_no == 0 and state.dice_dealer:
            dealer, dealer_rolls = roll_dealer(rng, 4)
            dice = dealer_rolls[dealer]              # 庄家定庄那两颗骰子兼作开牌骰
        else:
            dice = roll_dice(rng)
            dealer = 0 if hand_no == 0 else self._next_dealer(state)
        offset = open_offset(dice)
        wall, wall_flags = rotate_marked(wall, wall_flags, offset)
        if state.rig:
            rig_rng = random.Random((state.seed * 2_654_435_761) ^ (hand_no * 104_729) ^ 0x524947)
            if rig_rng.random() < state.rig_prob:
                wall, wall_flags = rig_deal(
                    wall, wall_flags, dealer, state.rig_types,
                    state.rig_floor_mix, state.rig_floor_pair, state.rig_budget, rig_rng,
                    seats=4, rig_seats=state.rig_seats)
        hands, hand_flags, pos = deal_opening_marked(wall, wall_flags, dealer, 4)
        winds = tuple((s - dealer) % 4 for s in range(4))   # 庄=东，下家=南，对家=西，上家=北
        round_wind = hand_no % 4                            # 东→南→西→北 按盘次转
        fresh = replace(
            state,
            tick=state.tick + 1,
            hand_no=hand_no,
            phase=PHASE_TURN,
            wall=wall, wall_transparent=wall_flags,
            wall_pos=pos, wall_tail=WALL_SIZE - 1,
            dice=dice, open_offset=offset,
            hands=hands, hand_transparent=hand_flags,
            melds=tuple(() for _ in range(4)),
            meld_transparent=tuple(() for _ in range(4)),
            meld_types=tuple(() for _ in range(4)),
            meld_froms=tuple(() for _ in range(4)),
            discards=tuple(() for _ in range(4)),
            discard_transparent=tuple(() for _ in range(4)),
            discard_total=0,
            dealer=dealer, winds=winds, round_wind=round_wind, dealer_rolls=dealer_rolls,
            to_act=dealer,
            last_discard=None, last_discard_transparent=True,
            last_draw=None, last_draw_transparent=True,
            last_draw_tail=False, last_draw_last=False,
            claim_seats=(), claim_mode="",
            last_win=None, last_result=None, last_horses=None,
            dora_indicators=(), last_dora=None,
            last_gang=None, gang_deltas=(0, 0, 0, 0), last_liuju=None,
            match_done=False,
        )
        if fresh.dora:
            fresh = self._flip_dora(fresh, 1)
        return self._draw(fresh, dealer)

    def _next_dealer(self, state: MahjongState) -> int:
        """庄家胡则连庄，否则庄位下移一位。"""
        if state.last_win is not None and state.last_win[0] == state.dealer:
            return state.dealer
        return (state.dealer + 1) % 4

    # --- 小工具 --------------------------------------------------------
    @staticmethod
    def _take_kind(hand, flags, kind, want_transparent: bool = True):
        """从手牌取一张指定牌，优先取玻璃牌（或暗牌），返回 (新牌, 新标记, 取的标记)。

        默认拿玻璃牌 = 默认把暗牌留在手里；带 :OPAQUE 的动作才主动拿暗牌。
        """
        idxs = [i for i, k in enumerate(hand) if k == kind]
        if not idxs:
            return None
        pick = next((i for i in idxs if bool(flags[i]) == want_transparent), idxs[0])
        flag = bool(flags[pick])
        new_hand = list(hand)
        new_flags = list(flags)
        new_hand.pop(pick)
        new_flags.pop(pick)
        return new_hand, new_flags, flag

    def _put_back(self, state: MahjongState, seat: int, hand, flags) -> tuple:
        hs, ms = _sort_hand_marked(hand, flags) if hand else ((), ())
        return self._set(state.hands, seat, hs), self._set(state.hand_transparent, seat, ms)

    @staticmethod
    def _set(tup: tuple, idx: int, value) -> tuple:
        out = list(tup)
        out[idx] = value
        return tuple(out)

    def _add_meld(self, state: MahjongState, seat: int, group: tuple[int, ...],
                  mtype: str, from_seat: int = -1,
                  flags: tuple[bool, ...] = ()) -> MahjongState:
        melds = list(state.melds[seat]) + [group]
        types = list(state.meld_types[seat]) + [mtype]
        froms = list(state.meld_froms[seat]) + [from_seat]
        fl = list(state.meld_transparent[seat]) + [tuple(bool(t) for t in flags)]
        return replace(
            state,
            melds=self._set(state.melds, seat, tuple(tuple(g) for g in melds)),
            meld_transparent=self._set(state.meld_transparent, seat, tuple(fl)),
            meld_types=self._set(state.meld_types, seat, tuple(types)),
            meld_froms=self._set(state.meld_froms, seat, tuple(froms)),
        )


# 兼容从 guangdong-mahjong 复制来的自检脚本
GuangdongMahjong = WaxiziMahjong

