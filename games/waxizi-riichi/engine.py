"""真瓦西子日麻（透明牌立直麻将，四人）：标准日麻内核 + 鹫巢透明牌 + 可选红中赖子。

平台薄内核六方法实现（duck-typed，不 import 平台层、不 import 其它游戏包，纯标准库）：
  init / observe / step / result / is_terminal / hash
  外加可选钩子 spectate(state)：观战全局明牌帧，只给观众通道与回放用。

引擎分层（每层都能脱离对局单测）：
  1) 牌编码：34 种牌 x 4 张 = 136；透明标记绑定物理副本；赤 5 按首次出现标红
  2) 牌墙与发牌：14 张王牌（岭上 4 / 宝牌指示 5 / 里宝指示 5），发牌前可插拔 deal_stages
  3) 和牌分解：标准形 / 七对 / 国士，赖子感知（红中可当任意牌）
  4) 役种与符点：YAKU_TABLE 数据驱动，普通役 / 役满 / 双倍役满；符点上取整
  5) 对局状态机：turn（出牌方）→ claim（响应方）→ 结算帧 → 下一盘
  6) 结算：符点 → 点数，本场 / 立直棒 / 一炮多响 / 荒牌罚符，四家零和

规则取舍（真日麻底座 + 瓦西子透明牌，刻意收窄以适合 Agent 对战）：
  - **透明牌**：每种牌 4 张副本里默认 3 张玻璃（全桌明牌）、1 张暗牌（只对自己明牌）。
    透明标记绑定物理牌副本，跟牌走；和牌/向听/役种只吃 kind，不看标记。
    碰/杠默认用透明副本，带 `:OPAQUE` 后缀才用暗牌；打牌同理。
  - **发牌做局（rig，默认开）**：发牌前按 `deal_stages` 执行可插拔阶段，默认只有 `rig`。
    只允许在可摸牌山找 donor，朝「混一色 / 七对」方向补到近听档；绝不碰王牌区，
    每种仍 4 张、透明数不变，零和与可复现性全保；`rig=false` 或 `deal_stages=[]` 回到纯随机。
  - **标准日麻**：吃 / 碰 / 明杠 / 暗杠 / 补杠 / 抢杠；立直 / 一发 / 振听 / 里宝；
    本场 / 供托 / 一炮多响 / 荒牌罚符；无役不能和。
  - **宝牌**：开局 1 张指示牌，每次杠 +1，最多 5 张；赤 5 各 1 张；里宝只对立直和牌翻。
  - **红中（kind 31）是可选赖子**：`joker=true` 时才生效，可当任意牌参与和牌/向听；
    不能吃碰杠、不能主动打出；持赖子不能立直（立直后摸到赖子只能摸切）。
    含赖子的手牌番数封顶 `joker_han_cap`（默认 8），不计宝牌/赤/里。默认关闭。
  - 响应优先级：胡 > 杠 > 碰 > 吃；一炮多响默认开，按座位顺序全部成立。
  - 一局打 max_hands 盘（默认 4）；庄家和牌或听牌流局连庄，否则庄位下移。
  - **骰子定庄**：第一盘四家各摇两骰，总点数最大者坐庄（平点只重摇并列者）；
    庄家那两颗骰子直接当第一盘开牌骰。
  - **东南西北**：门风跟庄位走（庄=东，下家=南，对家=西，上家=北）；
    圈风按盘次转（第 1 盘东、第 2 盘南、第 3 盘西、第 4 盘北，超过 4 盘循环）。

牌面用 0..33 的 kind 整数（和牌/役种只看 kind）；四张副本另用布尔标记区分玻璃牌与暗牌：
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
DORA_POINT = 1                           # 每张宝牌 +1 番（不是分数；分数由符点表统一算）

# 发牌做局（牌力地板）：默认每盘按 rig_prob 挑 rig_seats 座，朝「混一色 / 七对」补到地板。
# 默认值统一在 DEFAULTS（见 WaxiziRiichi 配置），模块级不再放第二份，避免调参时两套数漂移。

TRANSPARENT_PER_KIND_DEFAULT = 3          # 每种牌 3 张玻璃牌 + 1 张暗牌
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


def _rig_seat_mix(w, f, slots, floor: int, rest_start: int, rest_end: int | None = None) -> bool:
    """把某座起手往「混一色」方向补一张（一次对换）；已达标或无牌可换返回 False。"""
    hand = [w[i] for i in slots]
    cnt = Counter(hand)
    suits = [sum(cnt.get(s * 9 + r, 0) for r in range(9)) for s in range(3)]
    best = max(range(3), key=lambda s: suits[s])
    target = set(range(best * 9, best * 9 + 9)) | set(range(HONOR_START, KIND_COUNT))
    if sum(1 for k in hand if k in target) >= floor:
        return False
    out_idxs = [i for i in slots if w[i] not in target]
    if not out_idxs:
        return False
    out_i = min(out_idxs, key=lambda i: _keep_value(w[i], cnt, target))
    donor_qs = [q for q in range(rest_start, rest_end or len(w)) if w[q] in target]
    if not donor_qs:
        return False
    c2 = cnt.copy()
    c2[w[out_i]] -= 1
    q = max(donor_qs, key=lambda q: _keep_value(w[q], c2, target))
    w[out_i], w[q] = w[q], w[out_i]
    f[out_i], f[q] = f[q], f[out_i]
    return True


def _rig_seat_pairs(w, f, slots, floor: int, rest_start: int, rest_end: int | None = None) -> bool:
    """把某座起手往「七对」方向补一对（一次对换）；已达标或无牌可换返回 False。"""
    hand = [w[i] for i in slots]
    cnt = Counter(hand)
    pairs = sum(1 for k, c in cnt.items() if c >= 2)
    if cnt.get(JOKER_KIND, 0) >= 1:            # 赖子当半个对子算
        pairs += 1
    if pairs >= floor:
        return False
    singles = [k for k, c in cnt.items() if c == 1]
    if len(singles) < 2:
        return False
    for x in singles:                          # x = 想凑成对的那个单张
        donor_qs = [q for q in range(rest_start, rest_end or len(w)) if w[q] == x]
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
             budget: int, rng: random.Random, seats: int = 4, rig_seats: int = 4,
             rest_end: int | None = None, exclude=()):
    """发牌做局：随机挑 rig_seats 座，各朝目标方向补几张（最多 budget 次对换）。

    日麻只允许在可摸牌山 [53, rest_end) 里找 donor，绝不碰王牌区。
    返回 (wall, flags, meta)；meta 形如 ("rig", ((seat, type), ...))。
    """
    w, f = list(wall), list(flags)
    types = tuple(t for t in types if t in ("honitsu", "chiitoi", "toitoi"))
    if not types or budget <= 0:
        return tuple(w), tuple(f), None
    slots, rest = opening_positions(dealer, seats)
    rig_seats = max(1, min(int(rig_seats), seats))
    blocked = set(exclude)
    allowed = [s for s in range(seats) if s not in blocked]
    if len(allowed) < rig_seats:
        allowed = list(range(seats))
    chosen = rng.sample(allowed, rig_seats)
    offset = rng.randrange(len(types))
    dirs = {s: types[(i + offset) % len(types)] for i, s in enumerate(chosen)}
    for _ in range(budget):
        progressed = False
        for s in chosen:
            if dirs[s] == "honitsu":
                progressed |= _rig_seat_mix(w, f, slots[s], floor_mix, rest, rest_end)
            else:
                progressed |= _rig_seat_pairs(w, f, slots[s], floor_pair, rest, rest_end)
        if not progressed:
            break
    return tuple(w), tuple(f), ("rig", tuple((s, dirs[s]) for s in sorted(chosen)))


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


# ---------------------------------------------------------------- 4) 日麻：役种 / 符 / 点数
#
# 「番种命中即加番」在这里不成立：日麻必须先有役，再算符，最后套点数表。
# 加役种只改 YAKU_TABLE 与 yaku_of 里的判定，不动状态机。

WINDS = (27, 28, 29, 30)
DRAGONS = (31, 32, 33)
TERMINAL_HONOR = (0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33)

# name: (门清番, 副露番, 类型)  类型: normal / yakuman / double
YAKU_TABLE = {
    "立直": (1, 0, "normal"),
    "一发": (1, 0, "normal"),
    "门清自摸": (1, 0, "normal"),
    "平和": (1, 0, "normal"),
    "断幺九": (1, 1, "normal"),
    "白": (1, 1, "normal"),
    "发": (1, 1, "normal"),
    "中": (1, 1, "normal"),
    "场风": (1, 1, "normal"),
    "门风": (1, 1, "normal"),
    "一杯口": (1, 0, "normal"),
    "岭上开花": (1, 1, "normal"),
    "抢杠": (1, 1, "normal"),
    "海底摸月": (1, 1, "normal"),
    "河底捞鱼": (1, 1, "normal"),
    "三色同顺": (2, 1, "normal"),
    "一气通贯": (2, 1, "normal"),
    "混全带幺九": (2, 1, "normal"),
    "七对子": (2, 0, "normal"),
    "对对和": (2, 2, "normal"),
    "三暗刻": (2, 2, "normal"),
    "三色同刻": (2, 2, "normal"),
    "小三元": (2, 2, "normal"),
    "混老头": (2, 2, "normal"),
    "二杯口": (3, 0, "normal"),
    "纯全带幺九": (3, 2, "normal"),
    "混一色": (3, 2, "normal"),
    "清一色": (6, 5, "normal"),
    "国士无双": (13, 0, "yakuman"),
    "四暗刻": (13, 0, "yakuman"),
    "大三元": (13, 0, "yakuman"),
    "小四喜": (13, 0, "yakuman"),
    "大四喜": (26, 0, "double"),
    "字一色": (13, 0, "yakuman"),
    "绿一色": (13, 0, "yakuman"),
    "清老头": (13, 0, "yakuman"),
    "九莲宝灯": (13, 0, "yakuman"),
    "四杠子": (13, 0, "yakuman"),
    "天和": (13, 0, "yakuman"),
    "地和": (13, 0, "yakuman"),
}

YAKU_LABEL = {"场风": "场风", "门风": "门风"}


def _is_honor(kind: int) -> bool:
    return kind >= HONOR_START


def _is_terminal(kind: int) -> bool:
    return kind < HONOR_START and kind % 9 in (0, 8)


def _is_terminal_honor(kind: int) -> bool:
    return _is_honor(kind) or _is_terminal(kind)


def _is_simple(kind: int) -> bool:
    return not _is_terminal_honor(kind)


def _suit_of(kind: int) -> int:
    return kind // 9 if kind < HONOR_START else -1


def _rank_of(kind: int) -> int:
    return kind % 9


def _seq_ok(start: int) -> bool:
    return 0 <= start < 27 and start % 9 <= 6


def _seq(start: int) -> tuple[int, int, int]:
    return (start, start + 1, start + 2)


# --- 胡牌形状 ----------------------------------------------------------

def _win_standard_no_chiitoi(tiles, melds: int, joker_kind) -> bool:
    """标准形（4 面子 + 将），不含七对。"""
    tiles = tuple(tiles)
    need = 4 - int(melds)
    if need < 0 or len(tiles) != need * 3 + 2:
        return False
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


def _chiitoi_ok(tiles, joker_kind) -> bool:
    """日麻七对：7 个不同对子，四张同牌不能拆成两对。"""
    tiles = tuple(tiles)
    if len(tiles) != 14:
        return False
    real, jokers = _split_jokers(tiles, joker_kind)
    cnt = Counter(real)
    if any(v > 2 for v in cnt.values()):
        return False
    pairs = sum(1 for v in cnt.values() if v == 2)
    singles = sum(1 for v in cnt.values() if v == 1)
    if singles > jokers or (jokers - singles) % 2:
        return False
    return pairs + singles + (jokers - singles) // 2 == 7


def is_kokushi(tiles, joker_kind=None) -> bool:
    tiles = tuple(tiles)
    if len(tiles) != 14:
        return False
    real, jokers = _split_jokers(tiles, joker_kind)
    cnt = Counter(real)
    if any(k not in KOKUSHI_SET for k in cnt):
        return False
    present = sum(1 for k in KOKUSHI_SET if cnt.get(k, 0) > 0)
    dup = sum(max(0, cnt.get(k, 0) - 1) for k in KOKUSHI_SET)
    need = max(0, 13 - present)
    if jokers < need:
        return False
    return dup + (jokers - need) >= 1


def is_winning_riichi(tiles, melds: int = 0, joker_kind=None) -> bool:
    if _win_standard_no_chiitoi(tiles, melds, joker_kind):
        return True
    if melds == 0:
        if _chiitoi_ok(tiles, joker_kind):
            return True
        if is_kokushi(tiles, joker_kind):
            return True
    return False


def waiting_riichi(tiles, melds: int = 0, joker_kind=None) -> list[int]:
    have = _counts(tiles)
    out = []
    for k in range(KIND_COUNT):
        if have[k] >= COPIES:
            continue
        if is_winning_riichi(tuple(tiles) + (k,), melds, joker_kind):
            out.append(k)
    return out


def _enum_sets(counts, need: int, jokers: int, acc: tuple, out: dict) -> None:
    """枚举面子拆分。赖子用 -1 占位，最后替换成具体牌。"""
    if need == 0:
        if sum(counts) == 0 and jokers == 0:
            key = tuple(sorted(acc))
            if key not in out:
                out[key] = tuple(acc)
        return
    if sum(counts) + jokers != need * 3:
        return
    low = next((k for k in range(KIND_COUNT) if counts[k] > 0), None)
    if low is None:
        if jokers == need * 3:
            key = tuple(sorted(acc + ((-1, -1, -1),) * need))
            if key not in out:
                out[key] = tuple(acc + ((-1, -1, -1),) * need)
        return

    def try_group(req: tuple[int, int, int]) -> None:
        c = list(counts)
        j = 0
        for k in req:
            if k < 0:
                j += 1
            else:
                if c[k] <= 0:
                    return
                c[k] -= 1
        if j > jokers:
            return
        _enum_sets(tuple(c), need - 1, jokers - j, acc + (tuple(req),), out)

    # 刻子（含赖子补位）
    if counts[low] >= 3:
        try_group((low, low, low))
    if counts[low] >= 2 and jokers >= 1:
        try_group((low, low, -1))
    if counts[low] >= 1 and jokers >= 2:
        try_group((low, -1, -1))

    # 顺子：low 可能落在起点、中张或终点
    for start in (low - 2, low - 1, low):
        if not _seq_ok(start):
            continue
        if start // 9 != low // 9 or start // 9 != (start + 2) // 9:
            continue
        seq = _seq(start)
        if not (seq[0] <= low <= seq[2]):
            continue
        req = []
        j = 0
        ok = True
        for k in seq:
            if counts[k] > 0:
                req.append(k)
            else:
                req.append(-1)
                j += 1
        if j > jokers:
            ok = False
        if ok and any(k >= 0 for k in req):
            try_group(tuple(req))


def _resolve_jokers(groups: tuple, jokers: int) -> tuple | None:
    """把 -1 占位补成具体牌；补不出来返回 None。

    刻子直接补同牌；顺子按已知两张的间距补缺口，间距不明时取最小合法解。
    """
    if jokers == 0:
        return groups if all(all(k >= 0 for k in g) for g in groups) else None
    out = []
    for g in groups:
        if -1 not in g:
            out.append(g)
            continue
        real = [k for k in g if k >= 0]
        if not real:
            return None
        if len(real) == 1:
            out.append((real[0], real[0], real[0]))
            continue
        a, b = sorted(real)
        if a == b:
            out.append((a, a, a))
            continue
        if b - a == 2:
            out.append((a, a + 1, b))
            continue
        if b - a == 1 and a % 9 >= 1:
            out.append((a - 1, a, b))
            continue
        if b - a == 1 and b % 9 <= 7:
            out.append((a, b, b + 1))
            continue
        return None
    return tuple(out)


def decompose_all(tiles, melds: int = 0, joker_kind=None) -> list[dict]:
    """列出所有可解释的胡牌形状（标准形 / 七对 / 国士）。"""
    tiles = tuple(tiles)
    need = 4 - int(melds)
    if need < 0 or len(tiles) != need * 3 + 2:
        return []
    real, jokers = _split_jokers(tiles, joker_kind)
    counts = _counts(real)
    shapes: dict = {}

    if melds == 0:
        if _chiitoi_ok(tiles, joker_kind):
            shapes[("chiitoi", (), ())] = {"type": "chiitoi", "groups": (), "pair": (), "tiles": tuple(sorted(tiles))}
        if is_kokushi(tiles, joker_kind):
            shapes[("kokushi", (), ())] = {"type": "kokushi", "groups": (), "pair": (), "tiles": tuple(sorted(tiles))}

    for p in range(KIND_COUNT):
        pair_uses = []
        if counts[p] >= 2:
            pair_uses.append((0, (p, p)))
        if counts[p] >= 1 and jokers >= 1:
            pair_uses.append((1, (p, p)))
        for used, pair in pair_uses:
            c = list(counts)
            c[p] -= 2 - used
            if c[p] < 0:
                continue
            found: dict = {}
            _enum_sets(tuple(c), need, jokers - used, (), found)
            for key, groups in found.items():
                resolved = _resolve_jokers(groups, jokers - used)
                if resolved is None:
                    continue
                skey = ("standard", tuple(sorted(resolved)), pair)
                if skey not in shapes:
                    shapes[skey] = {"type": "standard", "groups": resolved, "pair": pair, "tiles": tuple(sorted(tiles))}
    # 两个赖子当将
    if jokers >= 2:
        c = list(counts)
        found: dict = {}
        _enum_sets(tuple(c), need, jokers - 2, (), found)
        for key, groups in found.items():
            resolved = _resolve_jokers(groups, jokers - 2)
            if resolved is None:
                continue
            skey = ("standard", tuple(sorted(resolved)), (-1, -1))
            if skey not in shapes:
                shapes[skey] = {"type": "standard", "groups": resolved, "pair": (-1, -1), "tiles": tuple(sorted(tiles))}

    return list(shapes.values())


def shape_waits(shape: dict, win_kind: int) -> list[str]:
    """胡牌张在这副牌里的听牌形，可能不止一种（取分最高的那个）。"""
    if shape["type"] == "chiitoi":
        return ["tanki"]
    if shape["type"] == "kokushi":
        return ["kokushi"]
    waits = []
    pair = shape["pair"]
    if pair and (pair[0] == win_kind or pair[0] < 0):
        waits.append("tanki")
    for g in shape["groups"]:
        if win_kind not in g:
            continue
        if len(set(g)) == 1:
            waits.append("shabo")
            continue
        pos = g.index(win_kind)
        if pos == 1:
            waits.append("kanchan")
        elif pos == 0:
            waits.append("penchan" if g[0] % 9 == 0 else "ryanmen")
        else:
            waits.append("penchan" if g[2] % 9 == 8 else "ryanmen")
    return sorted(set(waits)) or ["ryanmen"]


# --- 役种 --------------------------------------------------------------

def _triplets(groups, pair):
    return [g for g in groups if len(g) == 3 and len(set(g)) == 1]


def _sequences(groups):
    return [g for g in groups if len(g) == 3 and len(set(g)) == 3]


def _concealed_triplet_count(shape, melds, meld_types, win_kind, ron) -> int:
    n = 0
    for g in _triplets(shape["groups"], shape["pair"]):
        if ron and win_kind in g:
            continue
        n += 1
    for g, t in zip(melds, meld_types):
        if len(g) == 4 and t == MELD_ANGANG:
            n += 1
    return n


def yaku_of(shape: dict, melds, meld_types, wait: str, ctx: dict) -> tuple[list, int, bool]:
    """返回 (役种列表[(名字,番)], 役满倍数合计, 是否有役)。"""
    groups = list(shape["groups"])
    pair = shape["pair"]
    all_groups = groups + [tuple(g) for g in melds]
    all_tiles = [k for g in all_groups for k in g] + list(pair)
    menzen = not any(t in (MELD_CHI, MELD_PENG, MELD_GANG) for t in meld_types)
    seat_wind = ctx["seat_wind"]
    round_wind = ctx["round_wind"]
    yaku: list[tuple[str, int]] = []
    yakuman: list[tuple[str, int]] = []

    def add(name: str) -> None:
        c, o, _ = YAKU_TABLE[name]
        han = c if menzen else o
        if han:
            yaku.append((name, han))

    def add_y(name: str) -> None:
        c, o, kind = YAKU_TABLE[name]
        if kind == "double":
            yakuman.append((name, 26))
        elif kind == "yakuman":
            yakuman.append((name, 13))
        elif c:
            yaku.append((name, c))

    # ---- 役满 ----
    if shape["type"] == "kokushi":
        add_y("国士无双")
        if ctx.get("kokushi_13"):
            yakuman.append(("国士无双十三面", 13))
    if shape["type"] == "standard":
        trips = _triplets(groups, pair)
        dragon_trips = [g for g in trips if g[0] in DRAGONS]
        wind_trips = [g for g in trips if g[0] in WINDS]
        if _concealed_triplet_count(shape, melds, meld_types, ctx["win_kind"], ctx["ron"]) >= 4:
            add_y("四暗刻")
            if wait == "tanki":
                yakuman.append(("四暗刻单骑", 13))
        if len(dragon_trips) == 3:
            add_y("大三元")
        if len(wind_trips) == 4:
            add_y("大四喜")
        elif len(wind_trips) == 3 and pair and pair[0] in WINDS:
            add_y("小四喜")
        if all(_is_honor(k) for k in all_tiles):
            add_y("字一色")
        if all(k in GREEN_KINDS for k in all_tiles):
            add_y("绿一色")
        if all(_is_terminal(k) for k in all_tiles):
            add_y("清老头")
        if len(melds) == 4 and all(len(g) == 4 for g in melds):
            add_y("四杠子")
        if menzen and len(melds) == 0:
            suits = {_suit_of(k) for k in all_tiles}
            if len(suits) == 1 and -1 not in suits:
                s = next(iter(suits))
                c = Counter(all_tiles)
                base = {0: 3, 1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 1, 7: 1, 8: 3}
                if all(c.get(s * 9 + r, 0) >= base[r] for r in range(9)) and sum(c.values()) == 14:
                    add_y("九莲宝灯")
                    if ctx.get("chuuren_9"):
                        yakuman.append(("纯正九莲宝灯", 13))
    if ctx.get("tenhou"):
        add_y("天和")
    if ctx.get("chiihou"):
        add_y("地和")

    if yakuman:
        return yakuman, sum(h for _, h in yakuman) // 13, True

    # ---- 普通役 ----
    if ctx.get("riichi"):
        add("立直")
        if ctx.get("ippatsu"):
            add("一发")
    if ctx.get("tsumo") and menzen:
        add("门清自摸")
    if ctx.get("after_gang"):
        add("岭上开花")
    if ctx.get("rob_gang"):
        add("抢杠")
    if ctx.get("haitei"):
        add("海底摸月")
    if ctx.get("houtei"):
        add("河底捞鱼")

    if shape["type"] == "chiitoi":
        add("七对子")
        ct = list(shape.get("tiles") or all_tiles)
        if all(_is_terminal_honor(k) for k in ct):
            add("混老头")
        if all(_is_simple(k) for k in ct) and ctx.get("kuitan", True):
            add("断幺九")
        return yaku, 0, bool(yaku)

    seqs = _sequences(groups) + [tuple(g) for g in melds if len(g) == 3 and len(set(g)) == 3]
    trips = _triplets(groups, pair)
    suits = {_suit_of(k) for k in all_tiles if k >= 0}
    has_honor = any(_is_honor(k) for k in all_tiles)

    if all(_is_simple(k) for k in all_tiles) and (menzen or ctx.get("kuitan", True)):
        add("断幺九")

    if menzen and not any(len(g) == 4 for g in melds):
        if all(len(set(g)) == 3 for g in groups) and pair and pair[0] not in DRAGONS \
                and pair[0] not in (seat_wind, round_wind) and wait == "ryanmen":
            add("平和")

    seq_count = Counter(seqs)
    pair2 = sum(v // 2 for v in seq_count.values())
    if menzen:
        if pair2 >= 2:
            add("二杯口")
        elif pair2 == 1:
            add("一杯口")

    for start in range(7):
        if all(tuple((s * 9 + start, s * 9 + start + 1, s * 9 + start + 2)) in seqs
               for s in range(3)):
            add("三色同顺")
            break

    for suit in range(3):
        if all(tuple((suit * 9 + r, suit * 9 + r + 1, suit * 9 + r + 2)) in seqs
               for r in (0, 3, 6)):
            add("一气通贯")
            break

    if all(_is_terminal_honor(k) for k in all_tiles):
        add("混老头")
    if all(len(set(g)) == 1 for g in all_groups):
        add("对对和")
    if _concealed_triplet_count(shape, melds, meld_types, ctx["win_kind"], ctx["ron"]) >= 3:
        add("三暗刻")

    for k in (27, 28, 29, 30, 31, 32, 33):
        if any(g[0] == k for g in trips):
            if k in DRAGONS:
                add({31: "中", 32: "发", 33: "白"}[k])
            elif k == seat_wind:
                add("门风")
            elif k == round_wind:
                add("场风")

    if len([g for g in trips if g[0] in DRAGONS]) == 2 and pair and pair[0] in DRAGONS:
        add("小三元")

    # 三色同刻
    for r in range(9):
        if all(any(g[0] == s * 9 + r for g in trips) for s in range(3)):
            add("三色同刻")
            break

    # 混全 / 纯全
    if seqs and all(any(_is_terminal_honor(k) for k in g) for g in all_groups) \
            and pair and any(_is_terminal_honor(k) for k in pair):
        if has_honor:
            add("混全带幺九")
        else:
            add("纯全带幺九")

    # 混一色 / 清一色
    number_suits = {s for s in suits if s >= 0}
    if len(number_suits) == 1:
        if has_honor:
            add("混一色")
        else:
            add("清一色")

    return yaku, 0, bool(yaku)


# --- 符 ----------------------------------------------------------------

def _pair_fu(pair, seat_wind: int, round_wind: int) -> int:
    if not pair or pair[0] < 0:
        return 0
    k = pair[0]
    f = 0
    if k in DRAGONS:
        f += 2
    if k == seat_wind:
        f += 2
    if k == round_wind:
        f += 2
    return f


def _is_pinfu(shape, melds, meld_types, wait, pair, seat_wind, round_wind, menzen) -> bool:
    if not menzen or shape["type"] != "standard":
        return False
    if any(len(g) == 4 for g in melds):
        return False
    if any(len(set(g)) != 3 for g in shape["groups"]):
        return False
    if any(len(g) == 3 and len(set(g)) == 1 for g in melds):
        return False
    return wait == "ryanmen" and _pair_fu(pair, seat_wind, round_wind) == 0


def fu_of(shape, melds, meld_types, wait, menzen, tsumo,
          seat_wind: int, round_wind: int, ron: bool, win_kind: int) -> int:
    if shape["type"] == "chiitoi":
        return 25
    if shape["type"] == "kokushi":
        return 25
    if _is_pinfu(shape, melds, meld_types, wait, shape["pair"], seat_wind, round_wind, menzen) and tsumo:
        return 20

    fu = 20
    if tsumo:
        fu += 2
    if menzen and ron:
        fu += 10
    fu += _pair_fu(shape["pair"], seat_wind, round_wind)

    for g in shape["groups"]:
        if len(set(g)) == 1:
            concealed = not (ron and win_kind in g)
            if _is_terminal_honor(g[0]):
                fu += 8 if concealed else 4
            else:
                fu += 4 if concealed else 2
    for g, t in zip(melds, meld_types):
        kan = len(g) == 4
        concealed = t == MELD_ANGANG
        if _is_terminal_honor(g[0]):
            fu += (32 if concealed else 16) if kan else (8 if concealed else 4)
        else:
            fu += (16 if concealed else 8) if kan else (4 if concealed else 2)

    if wait in ("tanki", "kanchan", "penchan"):
        fu += 2
    return ((fu + 9) // 10) * 10


# --- 点数 --------------------------------------------------------------

def _ceil100(x: float) -> int:
    return ((int(x) + 99) // 100) * 100


def base_points(han: int, fu: int, yakuman: int = 0) -> int:
    if yakuman:
        return 8000 * yakuman
    if han >= 13:
        return 8000
    if han >= 11:
        return 6000
    if han >= 8:
        return 4000
    if han >= 6:
        return 3000
    if han >= 5:
        return 2000
    return min(fu * (2 ** (2 + han)), 2000)


def settle_payments(base: int, tsumo: bool, winner: int, dealer: int, honba: int) -> tuple[int, ...]:
    """四家点数增减（不含立直棒），零和。"""
    deltas = [0, 0, 0, 0]
    is_dealer = winner == dealer
    if tsumo:
        if is_dealer:
            each = _ceil100(base * 2) + 100 * honba
            for i in range(4):
                if i != winner:
                    deltas[i] -= each
                    deltas[winner] += each
        else:
            d_pay = _ceil100(base * 2) + 100 * honba
            o_pay = _ceil100(base) + 100 * honba
            for i in range(4):
                if i == winner:
                    continue
                pay = d_pay if i == dealer else o_pay
                deltas[i] -= pay
                deltas[winner] += pay
    else:
        # 荣和由调用方用 ron_deltas 指定放铳者
        deltas = [0, 0, 0, 0]
    return tuple(deltas)


def ron_deltas(base: int, winner: int, from_seat: int, dealer: int, honba: int) -> tuple[int, ...]:
    deltas = [0, 0, 0, 0]
    pay = _ceil100(base * (6 if winner == dealer else 4)) + 300 * honba
    deltas[winner] += pay
    deltas[from_seat] -= pay
    return tuple(deltas)
# ---------------------------------------------------------------- 5) 日麻状态
EAST = 0
DEAD_START = 122          # 可摸牌山 [0, 122)，王牌 [122, 136)
KAN_POS_START = 135       # 岭上牌 135..132
DORA_POS_START = 131      # 宝牌指示 131..127（最多 5 张）
URA_POS_START = 126       # 里宝指示 126..122（最多 5 张）
MAX_KANS = 4
KOKUSHI_SET = frozenset(TERMINAL_HONOR)
GREEN_KINDS = frozenset({19, 20, 21, 23, 25, 32})   # 2/3/4/6/8 索 + 发
MELD_CHI = "chi"
KYUUSHU = "KYUUSHU"
RIICHI = "RIICHI"
CHI = "CHI"
READY = "READY"                   # 本盘结束后的「准备下一盘」；四家齐了才自动发牌

DEFAULTS = {
    "max_hands": 4,               # 东风战 4 局；8 = 半庄
    "max_ticks": 6000,
    "start_score": 25000,
    "transparent_per_kind": 3,    # 每种 3 张透明 + 1 张暗牌
    "joker": True,                # 红中赖子：默认开，专门给对局提速；关掉即纯日麻
    "joker_han_cap": 8,
    "red_fives": 3,               # 赤 5 张数，按 万→筒→索 顺序各 1
    "kuitan": True,               # 食断
    "noten_penalty": True,
    "double_yakuman": True,
    "kyuushuu": False,            # 九种九牌默认关
    "multi_ron": True,
    "dice_dealer": True,
    "next_hand_ready": True,      # 每盘结算后停住，四家 READY 才自动开下一盘
    "deal_stages": ("rig",),      # 初始牌前的可插拔发牌管线
    "rig": True,
    "rig_prob": 0.45,
    "rig_seats": 1,
    "rig_no_repeat": True,
    "rig_types": ("honitsu", "chiitoi"),
    "rig_floor_mix": 10,
    "rig_floor_pair": 5,
    "rig_budget": 40,
}


@dataclass(frozen=True)
class RiichiState:
    seed: int
    hand_no: int
    dealer: int
    round_wind: int
    honba: int
    riichi_sticks: int
    scores: tuple
    wall: tuple
    wall_transparent: tuple
    wall_pos: int
    wall_tail: int
    dora_count: int
    kan_total: int
    hands: tuple
    hand_transparent: tuple
    hand_red: tuple
    melds: tuple
    meld_types: tuple
    meld_transparent: tuple
    meld_red: tuple
    meld_from: tuple
    discards: tuple
    discard_transparent: tuple
    discard_red: tuple
    discard_riichi: tuple
    discard_counts: tuple
    phase: str
    to_act: int
    claim_seats: tuple
    claim_mode: str
    last_discard: tuple | None
    last_discard_transparent: bool
    last_discard_red: bool
    last_draw: tuple | None
    last_draw_red: bool
    last_draw_transparent: bool
    last_draw_tail: bool
    last_draw_last: bool
    discard_total: int
    riichi: tuple
    riichi_waits: tuple
    ippatsu: tuple
    furiten: tuple
    temp_furiten: tuple
    red_used: tuple
    joker_kind: int | None
    joker_han_cap: int
    rig_info: tuple | None
    last_win: tuple | None
    last_result: tuple | None
    next_ready: tuple
    match_done: bool
    tick: int
    cfg: dict


class WaxiziRiichi:
    """真瓦西子日麻：日本立直麻将底座 + 透明牌 + 可选红中赖子 + 可插拔发牌做局。"""

    seats = 4
    actions = (
        [READY, "HU", "PASS", "STAY", "KYUUSHU", "PENG", "PENG:OPAQUE", "GANG", "GANG:OPAQUE"]
        + ["DISCARD:" + tile_str(k) for k in range(KIND_COUNT)]
        + ["DISCARD:" + tile_str(k) + OPAQUE_SUFFIX for k in range(KIND_COUNT)]
        + ["RIICHI:" + tile_str(k) for k in range(KIND_COUNT)]
        + ["GANG:" + tile_str(k) for k in range(KIND_COUNT)]
        + ["BUGANG:" + tile_str(k) for k in range(KIND_COUNT)]
        + ["CHI:3w4w", "CHI:4w5w", "CHI:5w6w", "CHI:3t4t", "CHI:4t5t", "CHI:5t6t",
           "CHI:3s4s", "CHI:4s5s", "CHI:5s6s"]
    )

    # --- 1) 初始化 ------------------------------------------------------
    def __init__(self, config: dict | None = None):
        cfg = dict(DEFAULTS)
        for k, v in (config or {}).items():
            cfg[k] = v
        cfg["deal_stages"] = tuple(str(s) for s in cfg["deal_stages"])
        cfg["rig_types"] = tuple(str(s) for s in cfg["rig_types"])
        self.cfg = cfg
        self._validate(cfg)

    @staticmethod
    def _validate(cfg: dict) -> None:
        if not 1 <= int(cfg["max_hands"]) <= 16:
            raise ValueError("max_hands 应在 1..16")
        if int(cfg["max_ticks"]) < 1:
            raise ValueError("max_ticks 至少 1")
        if int(cfg["start_score"]) < 1000:
            raise ValueError("start_score 至少 1000")
        if not 0 <= int(cfg["transparent_per_kind"]) <= COPIES:
            raise ValueError("transparent_per_kind 应在 0..4")
        if not 0 <= int(cfg["red_fives"]) <= 3:
            raise ValueError("red_fives 应在 0..3")
        if int(cfg["joker_han_cap"]) < 1:
            raise ValueError("joker_han_cap 至少 1 番")
        if not 0.0 <= float(cfg["rig_prob"]) <= 1.0:
            raise ValueError("rig_prob 应在 0..1")
        if not 1 <= int(cfg["rig_seats"]) <= 4:
            raise ValueError("rig_seats 应在 1..4")
        for name in cfg["deal_stages"]:
            if name not in ("rig",):
                raise ValueError(f"未知发牌阶段: {name!r}")
        for t in cfg["rig_types"]:
            if t not in ("honitsu", "chiitoi", "toitoi"):
                raise ValueError(f"未知做局方向: {t!r}")

    def init(self, seed: int, config: dict | None = None, seats: int = 4) -> RiichiState:
        if seats != 4:
            raise ValueError(f"真瓦西子日麻是四人局，收到 seats={seats}")
        if config:
            merged = dict(self.cfg)
            merged.update(config)
            merged["deal_stages"] = tuple(merged["deal_stages"])
            merged["rig_types"] = tuple(merged["rig_types"])
            self.cfg = merged
            self._validate(merged)
        cfg = self.cfg
        rng = random.Random((int(seed) * 1_000_003) ^ 0x5EED)
        dealer = 0
        if cfg["dice_dealer"]:
            dealer, _ = roll_dealer(rng, 4)
        base = RiichiState(
            seed=int(seed), hand_no=1, dealer=dealer, round_wind=EAST, honba=0,
            riichi_sticks=0, scores=tuple(int(cfg["start_score"]) for _ in range(4)),
            wall=(), wall_transparent=(), wall_pos=0, wall_tail=KAN_POS_START + 1,
            dora_count=1, kan_total=0,
            hands=tuple(() for _ in range(4)),
            hand_transparent=tuple(() for _ in range(4)),
            hand_red=tuple(() for _ in range(4)),
            melds=tuple(() for _ in range(4)),
            meld_types=tuple(() for _ in range(4)),
            meld_transparent=tuple(() for _ in range(4)),
            meld_red=tuple(() for _ in range(4)),
            meld_from=tuple(() for _ in range(4)),
            discards=tuple(() for _ in range(4)),
            discard_transparent=tuple(() for _ in range(4)),
            discard_red=tuple(() for _ in range(4)),
            discard_riichi=tuple(() for _ in range(4)),
            discard_counts=(0, 0, 0, 0),
            phase=PHASE_TURN, to_act=dealer, claim_seats=(), claim_mode="",
            last_discard=None, last_discard_transparent=True, last_discard_red=False,
            last_draw=None, last_draw_red=False, last_draw_transparent=True, last_draw_tail=False, last_draw_last=False,
            discard_total=0,
            riichi=(False, False, False, False),
            riichi_waits=((), (), (), ()),
            ippatsu=(False, False, False, False),
            furiten=(False, False, False, False),
            temp_furiten=(False, False, False, False),
            red_used=(0, 0, 0),
            joker_kind=31 if cfg["joker"] else None,
            joker_han_cap=int(cfg["joker_han_cap"]),
            rig_info=None, last_win=None, last_result=None,
            next_ready=(False, False, False, False),
            match_done=False, tick=0, cfg=cfg,
        )
        return self._new_hand(base)

    # --- 发牌 ----------------------------------------------------------
    def _deal(self, wall, flags, dealer: int, red_used: list[int]):
        """按真实发牌顺序发 53 张，同时按出现顺序标赤 5。"""
        order = [(dealer + i) % 4 for i in range(4)]
        hands = [[] for _ in range(4)]
        trans = [[] for _ in range(4)]
        reds = [[] for _ in range(4)]
        pos = 0

        def give(seat: int, n: int) -> None:
            nonlocal pos
            for _ in range(n):
                k = wall[pos]
                is_red = False
                if k in (4, 13, 22):
                    suit = k // 9
                    if suit < self.cfg["red_fives"] and red_used[suit] < 1:
                        red_used[suit] += 1
                        is_red = True
                hands[seat].append(k)
                trans[seat].append(bool(flags[pos]))
                reds[seat].append(is_red)
                pos += 1

        for _ in range(3):
            for s in order:
                give(s, 4)
        for s in order:
            give(s, 1)
        out_h, out_t, out_r = [], [], []
        for s in range(4):
            hs, ts, rs = _sort3(hands[s], trans[s], reds[s])
            out_h.append(hs)
            out_t.append(ts)
            out_r.append(rs)
        return tuple(out_h), tuple(out_t), tuple(out_r), pos

    def _stage_rig(self, wall, flags, dealer, hand_no, seed, prev_rig):
        cfg = self.cfg
        if not cfg["rig"]:
            return wall, flags, None
        rng = random.Random(f"{int(seed)}:{int(hand_no)}:rig")
        if rng.random() >= float(cfg["rig_prob"]):
            return wall, flags, None
        exclude = ()
        if cfg["rig_no_repeat"] and prev_rig:
            exclude = tuple(s for s, _t in prev_rig)
        w, f, meta = rig_deal(
            wall, flags, dealer, cfg["rig_types"],
            int(cfg["rig_floor_mix"]), int(cfg["rig_floor_pair"]),
            int(cfg["rig_budget"]), rng, seats=4,
            rig_seats=int(cfg["rig_seats"]), rest_end=DEAD_START, exclude=exclude,
        )
        return w, f, meta

    def _new_hand(self, state: RiichiState) -> RiichiState:
        cfg = self.cfg
        rng = random.Random((state.seed * 1_000_003) ^ (state.hand_no * 7919) ^ 0x4D4A)
        wall = build_wall(rng)
        flags = assign_transparency(rng, wall, int(cfg["transparent_per_kind"]))
        dice = roll_dice(rng)
        offset = open_offset(dice)
        wall, flags = rotate_marked(wall, flags, offset)

        dead_wall = (tuple(wall[DEAD_START:]), tuple(flags[DEAD_START:]))
        prev_rig = None
        if state.rig_info and state.rig_info[0] == "rig":
            prev_rig = state.rig_info[1]
        state = replace(state, rig_info=None)
        for name in cfg["deal_stages"]:
            if name == "rig":
                wall, flags, meta = self._stage_rig(wall, flags, state.dealer,
                                                    state.hand_no, state.seed, prev_rig)
                if meta:
                    state = replace(state, rig_info=meta)
        if (tuple(wall[DEAD_START:]), tuple(flags[DEAD_START:])) != dead_wall:
            raise AssertionError("发牌阶段动了王牌区")
        if sorted(wall) != sorted(k for k in range(KIND_COUNT) for _ in range(COPIES)):
            raise AssertionError("发牌阶段改了牌种张数")

        red_used = [0, 0, 0]
        hands, htrans, hred, pos = self._deal(wall, flags, state.dealer, red_used)

        fresh = replace(
            state, tick=state.tick + 1,
            phase=PHASE_TURN, wall=tuple(wall), wall_transparent=tuple(flags),
            wall_pos=pos, wall_tail=KAN_POS_START + 1,
            dora_count=1, kan_total=0,
            hands=hands, hand_transparent=htrans, hand_red=hred,
            melds=tuple(() for _ in range(4)),
            meld_types=tuple(() for _ in range(4)),
            meld_transparent=tuple(() for _ in range(4)),
            meld_red=tuple(() for _ in range(4)),
            meld_from=tuple(() for _ in range(4)),
            discards=tuple(() for _ in range(4)),
            discard_transparent=tuple(() for _ in range(4)),
            discard_red=tuple(() for _ in range(4)),
            discard_riichi=tuple(() for _ in range(4)),
            discard_counts=(0, 0, 0, 0),
            to_act=state.dealer, claim_seats=(), claim_mode="",
            last_discard=None, last_discard_transparent=True, last_discard_red=False,
            last_draw=None, last_draw_red=False, last_draw_transparent=True, last_draw_tail=False, last_draw_last=False,
            discard_total=0,
            riichi=(False, False, False, False), riichi_waits=((), (), (), ()),
            ippatsu=(False, False, False, False),
            furiten=(False, False, False, False),
            temp_furiten=(False, False, False, False),
            red_used=tuple(red_used),
            match_done=False, last_win=None, last_result=None,
            next_ready=(False, False, False, False),
        )
        return self._draw(fresh, state.dealer)

    # --- 合法动作 ------------------------------------------------------
    def _next_hand_pending(self, state: RiichiState) -> bool:
        """本盘结束后是否真的还有下一盘；最后一盘/有人击穿 0 点就直接收局。"""
        if state.match_done or state.phase != PHASE_OVER:
            return False
        if int(state.hand_no) >= int(state.cfg["max_hands"]):
            return False
        return all(s >= 0 for s in state.scores)

    def _legal(self, state: RiichiState, seat: int) -> list[str]:
        if state.match_done:
            return [STAY]
        if state.phase == PHASE_OVER:
            if (state.cfg.get("next_hand_ready", True)
                    and self._next_hand_pending(state)
                    and not state.next_ready[seat]):
                return [READY, STAY]
            return [STAY]
        if state.phase == PHASE_TURN and seat == state.to_act:
            return self._legal_turn(state, seat)
        if state.phase == PHASE_CLAIM and seat in state.claim_seats:
            return self._legal_claim(state, seat)
        return [STAY]

    def _can_win(self, state, seat, win_kind, tsumo, from_seat=-1, rob=False) -> bool:
        return self._evaluate_win(state, seat, win_kind, tsumo, from_seat, rob) is not None

    def _is_first_turn(self, state, seat: int) -> bool:
        return state.discard_counts[seat] == 0 and not state.melds[seat]

    def _kyuushuu_ok(self, state, seat: int) -> bool:
        if not self.cfg["kyuushuu"] or not self._is_first_turn(state, seat):
            return False
        hand = state.hands[seat]
        if len(hand) % 3 != 2:
            return False
        kinds = {k for k in hand if _is_terminal_honor(k)}
        return len(kinds) >= 9

    def _riichi_discard_ok(self, state, seat: int, kind: int) -> bool:
        if state.riichi[seat] or state.scores[seat] < 1000:
            return False
        if any(t != MELD_ANGANG for t in state.meld_types[seat]):
            return False
        hand = list(state.hands[seat])
        if kind == state.joker_kind or kind not in hand:
            return False
        hand.remove(kind)
        return bool(waiting_riichi(tuple(hand), 0, state.joker_kind))

    def _kan_waits_ok(self, state, seat: int, hand_after: tuple, melds_after: int) -> bool:
        if not state.riichi[seat]:
            return True
        waits = set(waiting_riichi(tuple(hand_after), melds_after, state.joker_kind))
        return set(state.riichi_waits[seat]).issubset(waits)

    def _kan_counts(self, state) -> list[int]:
        return [sum(1 for g in state.melds[i] if len(g) == 4) for i in range(4)]

    def _legal_turn(self, state, seat: int) -> list[str]:
        hand = list(state.hands[seat])
        jk = state.joker_kind
        melds = state.melds[seat]
        out: list[str] = []
        draw_kind = state.last_draw[1] if state.last_draw and state.last_draw[0] == seat else None

        if draw_kind is not None and self._can_win(state, seat, draw_kind, True):
            out.append(HU)
        if self._kyuushuu_ok(state, seat):
            out.append(KYUUSHU)

        if state.riichi[seat]:
            if draw_kind is not None:
                out.append("DISCARD:" + tile_str(draw_kind))
                if not state.hand_transparent[seat][hand.index(draw_kind)]:
                    out.append("DISCARD:" + tile_str(draw_kind) + OPAQUE_SUFFIX)
        else:
            for kind in sorted(set(hand)):
                if kind == jk:
                    continue
                out.append("DISCARD:" + tile_str(kind))
                idxs = [i for i, k in enumerate(hand) if k == kind]
                if any(not state.hand_transparent[seat][i] for i in idxs):
                    out.append("DISCARD:" + tile_str(kind) + OPAQUE_SUFFIX)
                if self._riichi_discard_ok(state, seat, kind):
                    out.append("RIICHI:" + tile_str(kind))

        cnt = Counter(hand)
        if state.kan_total < MAX_KANS:
            for kind, n in sorted(cnt.items()):
                if n == 4 and kind != jk:
                    after = list(hand)
                    for _ in range(4):
                        after.remove(kind)
                    if self._kan_waits_ok(state, seat, tuple(after), len(melds) + 1):
                        out.append("GANG:" + tile_str(kind))
            for group, mtype in zip(melds, state.meld_types[seat]):
                if mtype == MELD_PENG and group[0] != jk and cnt.get(group[0], 0) >= 1:
                    after = list(hand)
                    after.remove(group[0])
                    if self._kan_waits_ok(state, seat, tuple(after), len(melds)):
                        out.append("BUGANG:" + tile_str(group[0]))
        return out or [STAY]

    def _legal_claim(self, state, seat: int) -> list[str]:
        if state.last_discard[1] == state.joker_kind:
            return [PASS]
        if state.claim_mode == CLAIM_ROB_GANG:
            kind = state.last_discard[1]
            out = []
            if not self._is_furiten(state, seat) \
                    and self._can_win(state, seat, kind, False, state.last_discard[0], True):
                out.append(HU)
            out.append(PASS)
            return out
        kind = state.last_discard[1]
        from_seat = state.last_discard[0]
        hand = state.hands[seat]
        jk = state.joker_kind
        out: list[str] = []
        if not self._is_furiten(state, seat) \
                and self._can_win(state, seat, kind, False, from_seat):
            out.append(HU)
        if not state.riichi[seat]:
            n = hand.count(kind)
            if n >= 3 and kind != jk and state.kan_total < MAX_KANS:
                out.append(GANG)
                if any(not state.hand_transparent[seat][i]
                       for i, k in enumerate(hand) if k == kind):
                    out.append(GANG + OPAQUE_SUFFIX)
            if n >= 2 and kind != jk:
                out.append(PENG)
                if any(not state.hand_transparent[seat][i]
                       for i, k in enumerate(hand) if k == kind):
                    out.append(PENG + OPAQUE_SUFFIX)
            if seat == (from_seat + 1) % 4 and _suit_of(kind) >= 0:
                for pair in _chi_pairs(hand, kind):
                    out.append("CHI:" + tile_str(pair[0]) + tile_str(pair[1]))
        out.append(PASS)
        return out

    @staticmethod
    def _pick(state, seat: int, actions: list[dict]) -> str | None:
        act = actions[seat] if 0 <= seat < len(actions) else None
        name = act.get("action") if isinstance(act, dict) else None
        return name if isinstance(name, str) else None

    def _fallback(self, state, seat: int) -> str:
        legal = self._legal(state, seat)
        if HU in legal:
            return HU
        for name in legal:
            if name.startswith("DISCARD:"):
                return name
        if PASS in legal:
            return PASS
        return STAY

    # --- 观察 ----------------------------------------------------------
    def wall_left(self, state: RiichiState) -> int:
        return max(0, DEAD_START - state.wall_pos)

    def _dora_indicators(self, state) -> tuple:
        n = min(5, max(1, state.dora_count))
        return tuple(state.wall[DORA_POS_START - i] for i in range(n))

    def _ura_indicators(self, state) -> tuple:
        n = min(5, max(1, state.dora_count))
        return tuple(state.wall[URA_POS_START - i] for i in range(n))

    def _is_ready(self, state, seat: int) -> bool:
        hand = state.hands[seat]
        if len(hand) % 3 != 1:
            return False
        return bool(waiting_riichi(tuple(hand), len(state.melds[seat]), state.joker_kind))

    def _is_furiten(self, state, seat: int) -> bool:
        """振听：本盘漏和过、同巡打过听牌张，或自己的牌河里躺着自己的听牌张。"""
        if state.furiten[seat] or state.temp_furiten[seat]:
            return True
        hand = state.hands[seat]
        if len(hand) % 3 != 1:
            return False
        waits = waiting_riichi(tuple(hand), len(state.melds[seat]), state.joker_kind)
        river = set(state.discards[seat])
        return any(k in river for k in waits)

    def observe(self, state: RiichiState, seat: int, with_analysis: bool = True) -> dict:
        if not 0 <= seat < 4:
            seat = 0
        legal = self._legal(state, seat)
        hand = list(state.hands[seat])
        jk = state.joker_kind
        players = []
        for i in range(4):
            melds = []
            for group, flags, mtype, frm in zip(state.melds[i], state.meld_transparent[i],
                                                 state.meld_types[i], state.meld_from[i]):
                if mtype == MELD_ANGANG:
                    melds.append({"type": mtype, "tiles": [HIDDEN_MARK] * len(group),
                                  "count": len(group), "from": frm})
                else:
                    melds.append({"type": mtype, "tiles": [tile_str(k) for k in group],
                                  "transparent": list(flags), "from": frm})
            glass = Counter(k for k, t in zip(state.hands[i], state.hand_transparent[i]) if t)
            open_tiles = [tile_str(k) for k in sorted(glass) for _ in range(glass[k])]
            opaque = len(state.hands[i]) - sum(glass.values())
            players.append({
                "seat": i,
                "hand_count": len(state.hands[i]),
                "hand_view": open_tiles + [HIDDEN_MARK] * opaque,
                "open_tiles": open_tiles,
                "opaque_count": opaque,
                "melds": melds,
                "discards": [tile_str(k) for k in state.discards[i]],
                "discards_transparent": list(state.discard_transparent[i]),
                "discards_red": list(state.discard_red[i]),
                "river_view": [
                    {"tile": tile_str(k), "transparent": bool(t), "red": bool(r),
                     "riichi": bool(ri)}
                    for k, t, r, ri in zip(state.discards[i], state.discard_transparent[i],
                                           state.discard_red[i], state.discard_riichi[i])
                ],
                "score": state.scores[i],
                "dealer": i == state.dealer,
                "wind": WIND_NAMES[(i - state.dealer) % 4],
                "riichi": bool(state.riichi[i]),
                "ippatsu": bool(state.ippatsu[i]),
                "furiten": bool(state.furiten[i] or state.temp_furiten[i]),
                "ready": self._is_ready(state, i),
                "next_ready": bool(state.next_ready[i]),
            })

        last_result = None
        if state.last_result is not None:
            hno, label, wins, liuju = state.last_result
            entries = [dict(w) for w in wins]
            deltas = [0, 0, 0, 0]
            for w in entries:
                for i, d in enumerate(w.get("deltas") or ()):
                    deltas[i] += d
            if liuju and liuju.get("deltas"):
                deltas = list(liuju["deltas"])
            last_result = {
                "hand_no": hno, "label": label,
                "wins": entries,
                "winners": [w["seat"] for w in entries],
                "deltas": deltas,
                "liuju": dict(liuju) if liuju else None,
            }
        last_discard = None
        if state.last_discard is not None:
            last_discard = {
                "seat": state.last_discard[0], "tile": tile_str(state.last_discard[1]),
                "transparent": state.last_discard_transparent,
                "red": state.last_discard_red,
            }
        last_draw = None
        if state.last_draw is not None:
            visible = state.last_draw[0] == seat or state.last_draw_transparent
            last_draw = {
                "seat": state.last_draw[0],
                "tile": tile_str(state.last_draw[1]) if visible else "",
                "hidden": not visible,
                "red": bool(state.last_draw_red) if visible else False,
                "tail": state.last_draw_tail,
            }
        visible = {
            "phase": state.phase,
            "hand_no": state.hand_no,
            "max_hands": int(state.cfg["max_hands"]),
            "kyoku": state.hand_no,
            "round_wind": WIND_NAMES[state.round_wind],
            "dealer": state.dealer,
            "honba": state.honba,
            "riichi_sticks": state.riichi_sticks,
            "wall_left": self.wall_left(state),
            "kan_total": state.kan_total,
            "to_act": state.to_act,
            "claim_seats": list(state.claim_seats),
            "claim_mode": state.claim_mode,
            "last_discard": last_discard,
            "last_draw": last_draw,
            "players": players,
            "last_result": last_result,
            "next_hand_ready": bool(state.cfg.get("next_hand_ready", True)),
            "next_ready": list(state.next_ready),
            "ready_count": sum(1 for r in state.next_ready if r),
            "ready_seats": [i for i, r in enumerate(state.next_ready) if r],
            "dora_count": state.dora_count,
            "dora_indicators": [tile_str(k) for k in self._dora_indicators(state)],
            "dora_kinds": [tile_str(k) for k in dora_kinds(self._dora_indicators(state))],
            "transparent_per_kind": int(state.cfg["transparent_per_kind"]),
            "joker": tile_str(jk) if jk is not None else "",
            "joker_han_cap": state.joker_han_cap,
            "red_fives": int(state.cfg["red_fives"]),
            "discard_total": state.discard_total,
            "match_done": state.match_done,
            "size": 4,
        }
        pairs = sorted(zip(hand, state.hand_transparent[seat], state.hand_red[seat]),
                       key=lambda p: p[0])
        return {
            "tick": state.tick,
            "you": {
                "seat": seat,
                "hand": [tile_str(k) for k, _t, _r in pairs],
                "hand_transparent": [bool(t) for _k, t, _r in pairs],
                "hand_red": [bool(r) for _k, _t, r in pairs],
                "melds": [
                    {"type": t, "tiles": [tile_str(k) for k in group],
                     "transparent": list(flags), "red": list(red), "from": f}
                    for group, flags, red, t, f in zip(
                        state.melds[seat], state.meld_transparent[seat], state.meld_red[seat],
                        state.meld_types[seat], state.meld_from[seat])
                ],
                "draw": (tile_str(state.last_draw[1])
                         if state.last_draw is not None and state.last_draw[0] == seat else ""),
                "your_turn": legal != [STAY],
                "can_win": HU in legal,
                "can_ready": READY in legal,
                "next_ready": bool(state.next_ready[seat]),
                "waiting": [tile_str(k) for k in
                            waiting_riichi(tuple(hand), len(state.melds[seat]), jk)],
                "shanten": self._best_shanten(_counts(hand), len(state.melds[seat]), jk),
                "riichi": bool(state.riichi[seat]),
                "furiten": bool(self._is_furiten(state, seat)),
                "score": state.scores[seat],
                "wind": WIND_NAMES[(seat - state.dealer) % 4],
                "analysis": self._analyze(state, seat, legal) if with_analysis else None,
            },
            "visible": visible,
            "legal_actions": legal,
        }

    # --- 视角内辅助分析（信息集口径 / 纯确定性 / 仅供本座） ------------------
    #
    # 只由本座自己的手牌 + 公共可见信息推导，绝不读牌山顺序、别家暗牌或做局信息；
    # 全程零 RNG，同局面必得同 analysis，不进入 state、不影响对局 hash。

    def _seen_all(self, state: "RiichiState", seat: int) -> list[int]:
        """本座「已见」每种牌的张数：手牌 + 己方副露 + 各家牌河 + 他家明手/明副露 + 宝牌指示。"""
        seen = [0] * KIND_COUNT
        for k in state.hands[seat]:
            seen[k] += 1
        for group in state.melds[seat]:
            for k in group:
                seen[k] += 1
        for i in range(4):
            if i != seat:
                for k, t in zip(state.hands[i], state.hand_transparent[i]):
                    if t:
                        seen[k] += 1
                for group, mtype in zip(state.melds[i], state.meld_types[i]):
                    if mtype == MELD_ANGANG:
                        continue
                    for k in group:
                        seen[k] += 1
            for k in state.discards[i]:          # 牌河永远亮面，自己牌河也算已见
                seen[k] += 1
        for k in self._dora_indicators(state):   # 宝牌指示牌可见
            seen[k] += 1
        return seen

    @staticmethod
    def _reach_prob(unseen: int, ukeire: int, draws: int) -> float:
        """闭式：接下来 draws 次自摸里至少摸到一张进张的概率（超几何，无放回）。"""
        if ukeire <= 0 or unseen <= 0:
            return 0.0
        if ukeire >= unseen:
            return 1.0
        miss = 1.0
        for i in range(draws):
            denom = unseen - i
            if denom <= 0:
                break
            miss *= (unseen - ukeire - i) / denom
        return round(1.0 - miss, 3)

    @staticmethod
    def _value_tier(han: int) -> str:
        if han >= 13:
            return "役满"
        if han >= 11:
            return "三倍满"
        if han >= 8:
            return "倍满"
        if han >= 6:
            return "跳满"
        if han >= 5:
            return "满贯"
        if han >= 3:
            return "中牌(3-4番)"
        return "小牌(1-2番)"

    @staticmethod
    def _rel_name(seat: int, other: int) -> str:
        return {1: "下家", 2: "对家", 3: "上家", 0: "自己"}[(other - seat) % 4]

    @staticmethod
    def _chiitoi_shanten(counts, jk: int | None) -> int:
        """七对子向听（赖子可补单张、也可互相成对）。"""
        c = list(counts)
        j = 0
        if jk is not None:
            j = c[jk]
            c[jk] = 0
        pairs = sum(x // 2 for x in c)
        singles = sum(1 for x in c if x % 2)
        use = min(j, singles)
        pairs += use
        j -= use
        pairs += j // 2
        return max(-1, 6 - pairs)

    @staticmethod
    def _kokushi_shanten(counts, jk: int | None) -> int:
        """国士无双向听（赖子先补缺的幺九字，再补对子）。"""
        c = list(counts)
        j = 0
        if jk is not None:
            j = c[jk]
            c[jk] = 0
        present = sum(1 for k in KOKUSHI_SET if c[k] > 0)
        missing = len(KOKUSHI_SET) - present
        has_pair = any(c[k] >= 2 for k in KOKUSHI_SET)
        fill = min(j, missing)
        missing -= fill
        j -= fill
        need_pair = 0 if has_pair else 1
        if need_pair and j > 0:
            need_pair = 0
            j -= 1
        if missing == 0 and need_pair == 0:
            return -1
        return max(-1, missing + need_pair)

    def _best_shanten(self, counts, n_meld: int, jk: int | None) -> int:
        """综合向听：标准型 / 七对子 / 国士三者取最小（副露后只看标准型）。"""
        s = shanten_counts(counts, n_meld, jk)
        if n_meld == 0:
            s = min(s, self._chiitoi_shanten(counts, jk),
                    self._kokushi_shanten(counts, jk))
        return s

    def _danger_kind(self, kind: int, state: "RiichiState", seat: int,
                     riichi_seats: list[int]) -> int:
        """这张牌打出去的危险度 0（放铳风险低）~3（很危险），只看立直家。"""
        score = 0
        rank = kind % 9 if kind < HONOR_START else -1
        base = kind - rank if kind < HONOR_START else -1
        for i in riichi_seats:
            river = set(state.discards[i])
            if kind in river:                     # 现物：他打过
                s = 0
            else:
                s = 2
                if kind < HONOR_START:            # 筋：他河里有 r±3
                    if rank - 3 >= 0 and (base + rank - 3) in river:
                        s = 1
                    elif rank + 3 <= 8 and (base + rank + 3) in river:
                        s = 1
                    if s == 2 and 2 <= rank <= 6:  # 中张更危险
                        s = 3
                if state.ippatsu[i]:
                    s = min(3, s + 1)
            if s > score:
                score = s
        return score

    def _route_analysis(self, state: "RiichiState", seat: int, hand: list[int],
                        n_meld: int, jk: int | None, rem: list[int],
                        unseen_total: int, dora_set: set[int]) -> list[dict]:
        """手役路线（静态可达性）：用「限定牌池后重算向听 + 池内进张 + 超几何 reach」。"""
        counts = _counts(hand)
        meld_tiles = [k for g in state.melds[seat] for k in g]
        jokers = counts[jk] if jk is not None else 0

        specs = [("断幺九", "断幺九", lambda k: _is_simple(k))]
        for s in range(3):
            specs.append((f"混一色·{SUIT_NAMES[s]}", "混一色",
                          lambda k, s=s: _suit_of(k) == s or _is_honor(k)))
        for s in range(3):
            specs.append((f"清一色·{SUIT_NAMES[s]}", "清一色",
                          lambda k, s=s: _suit_of(k) == s))
        specs.append(("混老头", "混老头", lambda k: _is_terminal_honor(k)))
        specs.append(("字一色", "字一色", lambda k: _is_honor(k)))

        routes: list[dict] = []
        for label, yaku, allowed in specs:
            if any((not allowed(k)) and k != jk for k in meld_tiles):
                continue                          # 已有副露与该路线冲突
            filtered = [0] * KIND_COUNT
            for k in range(KIND_COUNT):
                if jk is not None and k == jk:
                    filtered[k] = counts[k]       # 赖子永远可当万能
                elif allowed(k):
                    filtered[k] = counts[k]
            if sum(filtered) - jokers < 3:        # 该门几乎没货，跳过
                continue
            rsh = shanten_counts(tuple(filtered), n_meld, jk)
            if rsh > 3:
                continue
            uke_total = 0
            uke_detail: dict[int, int] = {}
            for u in range(KIND_COUNT):
                if u == jk or rem[u] <= 0 or not allowed(u):
                    continue
                c2 = list(filtered)
                c2[u] += 1
                if shanten_counts(tuple(c2), n_meld, jk) < rsh:
                    uke_total += rem[u]
                    uke_detail[u] = rem[u]
            drop = sum(counts[k] for k in range(KIND_COUNT)
                       if k != jk and not allowed(k))
            est_han = YAKU_TABLE.get(yaku, (0, 0, "normal"))[0] + sum(
                counts[k] for k in dora_set)
            routes.append({
                "yaku": yaku, "label": label, "shanten": rsh,
                "ukeire_total": uke_total, "drop": drop,
                "reach_3": self._reach_prob(unseen_total, uke_total, 3),
                "reach_5": self._reach_prob(unseen_total, uke_total, 5),
                "est_han": est_han, "value_tier": self._value_tier(est_han),
            })

        if n_meld == 0:                           # 七对 / 国士：仅门清
            csh = self._chiitoi_shanten(counts, jk)
            if csh <= 3:
                uke_total = 0
                for u in range(KIND_COUNT):
                    if u == jk or rem[u] <= 0:
                        continue
                    c2 = list(counts)
                    c2[u] += 1
                    if self._chiitoi_shanten(c2, jk) < csh:
                        uke_total += rem[u]
                est_han = YAKU_TABLE["七对子"][0] + sum(counts[k] for k in dora_set)
                routes.append({
                    "yaku": "七对子", "label": "七对子", "shanten": csh,
                    "ukeire_total": uke_total, "drop": 0,
                    "reach_3": self._reach_prob(unseen_total, uke_total, 3),
                    "reach_5": self._reach_prob(unseen_total, uke_total, 5),
                    "est_han": est_han, "value_tier": self._value_tier(est_han),
                })
            ksh = self._kokushi_shanten(counts, jk)
            if ksh <= 3:
                present = {k for k in range(KIND_COUNT)
                           if counts[k] and _is_terminal_honor(k)}
                missing = KOKUSHI_SET - present
                uke_total = sum(rem[u] for u in sorted(missing))
                routes.append({
                    "yaku": "国士无双", "label": "国士无双", "shanten": ksh,
                    "ukeire_total": uke_total, "drop": 0,
                    "reach_3": self._reach_prob(unseen_total, uke_total, 3),
                    "reach_5": self._reach_prob(unseen_total, uke_total, 5),
                    "est_han": 13, "value_tier": "役满",
                })

        routes.sort(key=lambda r: (r["shanten"], -r["ukeire_total"]))
        return routes[:4]

    def _analyze(self, state: "RiichiState", seat: int, legal: list[str]) -> dict:
        jk = state.joker_kind
        hand = list(state.hands[seat])
        n_meld = len(state.melds[seat])
        seen = self._seen_all(state, seat)
        rem = [max(0, COPIES - seen[k]) for k in range(KIND_COUNT)]
        unseen_total = sum(rem)
        wall_left = self.wall_left(state)
        dora_set = set(dora_kinds(self._dora_indicators(state)))
        dora_in_hand = sum(1 for k in hand if k in dora_set)
        riichi_seats = [i for i in range(4) if i != seat and state.riichi[i]]
        must_act = legal != [STAY] and state.phase in (PHASE_TURN, PHASE_CLAIM)

        remaining = {tile_str(k): rem[k] for k in range(KIND_COUNT)}

        # ---- 出牌候选 ----
        discard_options: list[dict] = []
        best = None
        if any(a.startswith("DISCARD:") for a in legal):
            for name in legal:
                if not name.startswith("DISCARD:") or name.endswith(OPAQUE_SUFFIX):
                    continue
                k = parse_tile(name.split(":", 1)[1])
                if k == jk or k not in hand:
                    continue
                rest = list(hand)
                rest.remove(k)
                rcounts = _counts(rest)
                sh2 = self._best_shanten(rcounts, n_meld, jk)
                uke: dict[int, int] = {}
                total = 0
                for u in range(KIND_COUNT):
                    if u == jk or rem[u] <= 0:
                        continue
                    c2 = list(rcounts)
                    c2[u] += 1
                    if self._best_shanten(c2, n_meld, jk) < sh2:
                        uke[u] = rem[u]
                        total += rem[u]
                waits2 = waiting_riichi(tuple(rest), n_meld, jk)
                is_tenpai = bool(waits2)
                live = sum(rem[w] for w in waits2)
                danger = self._danger_kind(k, state, seat, riichi_seats)
                opt = {
                    "action": name, "tile": tile_str(k),
                    "shanten": sh2, "ukeire_total": total,
                    "ukeire": {tile_str(u): c for u, c in sorted(uke.items())},
                    "tenpai": is_tenpai,
                    "waits": [tile_str(w) for w in waits2], "live": live,
                    "danger": danger,
                }
                if is_tenpai:
                    opt["text"] = (f"打 {tile_str(k)}：听 {'、'.join(opt['waits'])}"
                                   f"（剩{live}张）")
                else:
                    top = sorted(uke.items(), key=lambda x: -x[1])[:4]
                    tail = ("（" + "、".join(f"{tile_str(u)}×{c}" for u, c in top) + "）"
                            if top else "（暂无有效进张）")
                    opt["text"] = f"打 {tile_str(k)}：{sh2}向听，进张{total}张{tail}"
                if danger >= 3:
                    opt["text"] += "，危险！"
                elif danger == 2:
                    opt["text"] += "，偏险"
                discard_options.append(opt)
            discard_options.sort(
                key=lambda o: (o["shanten"], -o["ukeire_total"], o["danger"]))
            best = discard_options[0] if discard_options else None

        # ---- 向听 / 听牌 ----
        if best is not None:
            hand_shanten = best["shanten"]
            tenpai = {"is": best["tenpai"], "waits": best["waits"], "live": best["live"]}
        else:
            hand_shanten = self._best_shanten(_counts(hand), n_meld, jk)
            if len(hand) % 3 == 1:
                w = waiting_riichi(tuple(hand), n_meld, jk)
                tenpai = {"is": hand_shanten == 0 and bool(w),
                          "waits": [tile_str(x) for x in w],
                          "live": sum(rem[x] for x in w)}
            else:
                tenpai = {"is": False, "waits": [], "live": 0}

        # ---- 手役路线 ----
        routes = (self._route_analysis(state, seat, hand, n_meld, jk, rem,
                                       unseen_total, dora_set) if must_act else [])

        # ---- 防守 ----
        threats = []
        for i in riichi_seats:
            safe = [tile_str(k) for k in range(KIND_COUNT) if k in set(state.discards[i])]
            threats.append({
                "seat": i, "rel": self._rel_name(seat, i),
                "wind": WIND_NAMES[(i - state.dealer) % 4],
                "riichi": True, "ippatsu": bool(state.ippatsu[i]),
                "safe": safe[:12],
                "text": (f"{self._rel_name(seat, i)}({WIND_NAMES[(i - state.dealer) % 4]}家)"
                         "已立直" + ("、一发" if state.ippatsu[i] else "")
                         + (f"，现物：{'、'.join(safe[:8])}" if safe else "，暂无现物")),
            })
        furiten = self._is_furiten(state, seat)
        stance = "neutral"
        if riichi_seats:
            if best is not None and best["tenpai"] and best["live"] >= 4:
                stance = "押"
            elif hand_shanten >= 2:
                stance = "引"

        # ---- 立直 ----
        riichi: dict = {"can": False}
        riichi_advice = None
        riichi_opts = [a for a in legal if a.startswith("RIICHI:")]
        if state.riichi[seat]:
            riichi = {"can": False, "already": True,
                      "waits": [tile_str(w) for w in
                                waiting_riichi(tuple(hand), n_meld, jk)]}
        elif riichi_opts:
            best_r = None
            for name in riichi_opts:
                k = parse_tile(name.split(":", 1)[1])
                if k not in hand:
                    continue
                rest = list(hand)
                rest.remove(k)
                w = waiting_riichi(tuple(rest), n_meld, jk)
                live = sum(rem[x] for x in w)
                key = (-len(w), -live)
                if best_r is None or key < best_r[0]:
                    best_r = (key, name, k, w, live)
            if best_r:
                _key, name, k, w, live = best_r
                rest13 = list(hand)
                rest13.remove(k)
                _h = list(state.hands)
                _h[seat] = tuple(rest13)
                rest_state = replace(state, hands=tuple(_h))
                melds = state.melds[seat]
                est = 0
                for wt in w:
                    ev = self._evaluate_win(rest_state, seat, wt, False, -1)
                    if ev:
                        est = max(est, ev["han"] + 1)      # +1 立直
                    elif decompose_all(tuple(rest13 + [wt]), n_meld, jk):
                        # 无其它役：立直本身就是役，至少 1 番 + 公开宝牌/赤
                        dora = self._count_dora(state, seat, rest13 + [wt], melds)
                        aka = sum(1 for r in state.hand_red[seat] if r)
                        v = 1 + dora + aka
                        if jk is not None and any(x == jk for x in rest13 + [wt]):
                            v = min(v, int(state.joker_han_cap))
                        est = max(est, v)
                riichi = {
                    "can": True, "action": name, "discard": tile_str(k),
                    "waits": [tile_str(x) for x in w], "live": live,
                    "est_han": est, "value_tier": self._value_tier(est),
                    "risk": "低" if live >= 5 else ("中" if live >= 3 else "高"),
                }
                wait_txt = "、".join(tile_str(x) for x in w)
                if live == 0:
                    riichi["recommend"] = "默听"
                    riichi_advice = "可立直，但听的张已全被打空（0 张），建议默听或等改听。"
                elif est >= 5 or live >= 5:
                    riichi["recommend"] = "立直"
                    riichi_advice = (f"建议立直：听 {wait_txt} 共{live}张，"
                                    f"估{est}番（{self._value_tier(est)}）。")
                else:
                    riichi["recommend"] = "默听"
                    riichi_advice = (f"可考虑默听：听 {wait_txt} 仅{live}张，"
                                    "立直收益有限，留手改张更灵活。")

        # ---- 人话摘要 ----
        summary: list[str] = [
            f"第 {state.hand_no} 盘，牌山还剩 {wall_left} 张（未见 {unseen_total} 张）。"
        ]
        if best is not None:
            if best["tenpai"]:
                summary.append(
                    f"你已听牌：打 {best['tile']} 后听 "
                    f"{'、'.join(best['waits'])}（共剩 {best['live']} 张见张）。")
            else:
                summary.append(
                    f"你当前 {best['shanten']} 向听，打 {best['tile']} 进张最广"
                    f"（共 {best['ukeire_total']} 张）。")
            if len(discard_options) > 1:
                alt = discard_options[1]
                summary.append(f"次选：{alt['text']}。")
        elif tenpai["is"]:
            summary.append(
                f"你在听牌：{'、'.join(tenpai['waits'])}，共剩 {tenpai['live']} 张见张。")
        else:
            summary.append(f"你当前 {hand_shanten} 向听。")

        if routes:
            r = routes[0]
            summary.append(
                f"最顺的路线是 {r['label']}：约 {r['shanten']} 向听，"
                f"3 巡内摸到进张的概率约 {int(r['reach_3'] * 100)}%，"
                f"成型约 {r['value_tier']}。")
            if len(routes) > 1:
                r2 = routes[1]
                summary.append(
                    f"其次 {r2['label']}：约 {r2['shanten']} 向听，"
                    f"3 巡内约 {int(r2['reach_3'] * 100)}%。")
        if threats:
            summary.append("防守：" + "；".join(t["text"] for t in threats)
                           + f"。当前姿态建议「{stance}」。")
        if riichi_advice:
            summary.append("立直：" + riichi_advice)

        notes: list[str] = []
        if furiten:
            notes.append("你处于振听：只能自摸，不能荣和他家打出的牌。")
        if dora_in_hand:
            notes.append(f"你手里有 {dora_in_hand} 张宝牌，打宝牌前务必想清楚。")
        if jk is not None and _counts(hand)[jk]:
            notes.append(f"你有 {_counts(hand)[jk]} 张赖子(红中)，可当任意牌用。")
        if best is not None and not best["tenpai"] and best["ukeire_total"] == 0:
            notes.append("当前没有能降低向听的牌，注意是否已死听、需要转张。")

        return {
            "basis": "info_set",
            "unseen_total": unseen_total,
            "wall_left": wall_left,
            "remaining": remaining,
            "hand_shanten": hand_shanten,
            "tenpai": tenpai,
            "discard_options": discard_options,
            "routes": routes,
            "defense": {"threats": threats, "furiten": furiten, "stance": stance},
            "riichi": riichi,
            "notes": notes,
            "summary": summary,
            "text": "\n".join(summary),
        }

    def spectate(self, state: RiichiState) -> dict:
        obs = self.observe(state, 0, with_analysis=False)
        visible = dict(obs["visible"])
        visible["spectator"] = True
        players = []
        for i, p in enumerate(visible.get("players") or []):
            hand = tuple(state.hands[i])
            row = dict(p)
            spairs = sorted(zip(hand, state.hand_transparent[i], state.hand_red[i]),
                            key=lambda x: x[0])
            row["hand"] = [tile_str(k) for k, _t, _r in spairs]
            row["hand_transparent"] = [bool(t) for _k, t, _r in spairs]
            row["hand_red"] = [bool(r) for _k, _t, r in spairs]
            row["draw"] = (tile_str(state.last_draw[1])
                           if state.last_draw is not None and state.last_draw[0] == i else "")
            row["waiting"] = [tile_str(k) for k in
                              waiting_riichi(hand, len(state.melds[i]), state.joker_kind)]
            row["shanten"] = self._best_shanten(_counts(hand), len(state.melds[i]), state.joker_kind)
            players.append(row)
        visible["players"] = players
        if state.phase == PHASE_OVER:
            visible["ura_indicators"] = [tile_str(k) for k in self._ura_indicators(state)]
        visible["rig_info"] = (
            {"stage": state.rig_info[0],
             "seats": [{"seat": s, "type": t} for s, t in state.rig_info[1]]}
            if state.rig_info else None
        )
        return {"tick": state.tick, "visible": visible}

    # --- 结算 / 终局 / 指纹 --------------------------------------------
    def result(self, state: RiichiState) -> dict:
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

    def is_terminal(self, state: RiichiState) -> bool:
        return state.match_done

    def hash(self, state: RiichiState) -> str:
        payload = (
            state.tick, state.hand_no, state.phase, state.wall_pos, state.wall_tail,
            state.dora_count, state.kan_total,
            state.hands, state.hand_transparent, state.hand_red,
            state.melds, state.meld_transparent, state.meld_red, state.meld_types,
            state.discards, state.discard_transparent, state.discard_red,
            state.discard_riichi, state.discard_counts, state.discard_total,
            state.dealer, state.round_wind, state.honba, state.riichi_sticks,
            state.scores, state.wall, state.wall_transparent,
            state.to_act, state.claim_seats, state.claim_mode,
            state.last_discard, state.last_discard_transparent, state.last_discard_red,
            state.last_draw, state.last_draw_red, state.last_draw_transparent, state.red_used,
            state.riichi, state.riichi_waits, state.ippatsu,
            state.furiten, state.temp_furiten,
            state.rig_info, state.match_done, state.next_ready,
        )
        return hashlib.sha1(repr(payload).encode("utf-8")).hexdigest()
    # --- 推进 ----------------------------------------------------------
    def step(self, state: RiichiState, actions: list[dict]) -> RiichiState:
        if state.match_done:
            return state
        if state.tick >= int(state.cfg["max_ticks"]):
            return replace(state, tick=state.tick + 1, phase=PHASE_OVER, match_done=True,
                           to_act=-1,
                           last_result=(state.hand_no, "timeout", (), None))
        if state.phase == PHASE_OVER:
            if not state.cfg.get("next_hand_ready", True) or not self._next_hand_pending(state):
                return self._advance(state)
            return self._ready_next(state, actions)
        if state.phase == PHASE_CLAIM:
            return self._resolve_claim(state, actions)
        seat = state.to_act
        return self._apply_turn(state, seat, self._pick(state, seat, actions))

    # --- 出牌方 --------------------------------------------------------
    def _apply_turn(self, state, seat: int, name: str | None) -> RiichiState:
        legal = self._legal_turn(state, seat)
        if name not in legal:
            name = self._fallback(state, seat)
            if name not in legal:
                return replace(state, tick=state.tick + 1)
        if name == KYUUSHU:
            return self._abort(state, "九种九牌")
        if name == HU:
            kind = state.last_draw[1] if state.last_draw and state.last_draw[0] == seat else None
            if kind is None:
                return replace(state, tick=state.tick + 1)
            return self._finish_win(state, [seat], kind, True, seat, False)
        if name.startswith(RIICHI + ":"):
            return self._declare_riichi(state, seat, parse_tile(name.split(":", 1)[1]))
        if name.startswith("DISCARD:"):
            raw = name.split(":", 1)[1]
            want_opaque = raw.endswith(OPAQUE_SUFFIX)
            if want_opaque:
                raw = raw[:-len(OPAQUE_SUFFIX)]
            return self._discard(state, seat, parse_tile(raw), not want_opaque)
        if name.startswith("GANG:"):
            return self._concealed_gang(state, seat, parse_tile(name.split(":", 1)[1]))
        if name.startswith("BUGANG:"):
            return self._added_gang(state, seat, parse_tile(name.split(":", 1)[1]))
        return replace(state, tick=state.tick + 1)

    def _declare_riichi(self, state, seat: int, kind: int) -> RiichiState:
        if not self._riichi_discard_ok(state, seat, kind):
            return replace(state, tick=state.tick + 1)
        hand = list(state.hands[seat])
        hand.remove(kind)
        waits = tuple(waiting_riichi(tuple(hand), 0, state.joker_kind))
        scores = list(state.scores)
        scores[seat] -= 1000
        nxt = replace(
            state,
            scores=tuple(scores),
            riichi_sticks=state.riichi_sticks + 1,
            riichi=self._set(state.riichi, seat, True),
            riichi_waits=self._set(state.riichi_waits, seat, waits),
            ippatsu=self._set(state.ippatsu, seat, True),
        )
        return self._discard(nxt, seat, kind, True, declare=True)

    def _discard(self, state, seat: int, kind: int,
                 want_transparent: bool = True, declare: bool = False) -> RiichiState:
        taken = _take_tile(state.hands[seat], state.hand_transparent[seat],
                           state.hand_red[seat], kind, want_transparent)
        if taken is None:
            return replace(state, tick=state.tick + 1)
        hand, trans, red, tflag, rflag = taken
        hs, ts, rs = _sort3(hand, trans, red)
        discards = [list(d) for d in state.discards]
        dflags = [list(f) for f in state.discard_transparent]
        dreds = [list(r) for r in state.discard_red]
        driichi = [list(r) for r in state.discard_riichi]
        discards[seat].append(kind)
        dflags[seat].append(tflag)
        dreds[seat].append(rflag)
        driichi[seat].append(bool(declare))
        counts = list(state.discard_counts)
        counts[seat] += 1

        ippatsu = list(state.ippatsu)
        if not declare:
            ippatsu[seat] = False

        # 同巡振听：打出的牌正好是自己的听牌张
        temp = list(state.temp_furiten)
        if kind in waiting_riichi(tuple(hs), len(state.melds[seat]), state.joker_kind):
            temp[seat] = True

        nxt = replace(
            state, tick=state.tick + 1,
            hands=self._set(state.hands, seat, hs),
            hand_transparent=self._set(state.hand_transparent, seat, ts),
            hand_red=self._set(state.hand_red, seat, rs),
            discards=tuple(tuple(d) for d in discards),
            discard_transparent=tuple(tuple(f) for f in dflags),
            discard_red=tuple(tuple(r) for r in dreds),
            discard_riichi=tuple(tuple(r) for r in driichi),
            discard_counts=tuple(counts),
            discard_total=state.discard_total + 1,
            last_discard=(seat, kind), last_discard_transparent=tflag, last_discard_red=rflag,
            last_draw=None, last_draw_red=False, last_draw_transparent=True,
            last_draw_tail=False, last_draw_last=False,
            ippatsu=tuple(ippatsu), temp_furiten=tuple(temp),
            to_act=-1,
        )
        abort = self._check_abort(nxt)
        if abort:
            return self._abort(nxt, abort)
        claimers = self._claimers(nxt, seat, kind)
        if claimers:
            return replace(nxt, phase=PHASE_CLAIM, claim_seats=claimers,
                           claim_mode=CLAIM_DISCARD)
        return self._draw(nxt, (seat + 1) % 4)

    def _check_abort(self, state) -> str | None:
        if all(state.riichi):
            return "四家立直"
        if state.discard_total == 4 and all(not m for m in state.melds) \
                and all(c == 1 for c in state.discard_counts):
            kinds = [state.discards[i][0] for i in range(4)]
            if all(k in WINDS for k in kinds) and len(set(kinds)) == 1:
                return "四风连打"
        if state.kan_total >= MAX_KANS and max(self._kan_counts(state)) < MAX_KANS:
            return "四杠散了"
        return None

    def _claimers(self, state, from_seat: int, kind: int) -> tuple[int, ...]:
        out = []
        for k in range(1, 4):
            s = (from_seat + k) % 4
            probe = replace(state, phase=PHASE_CLAIM, claim_seats=(s,),
                            claim_mode=CLAIM_DISCARD, last_discard=(from_seat, kind))
            opts = self._legal_claim(probe, s)
            if opts != [PASS]:
                out.append(s)
        return tuple(out)

    # --- 响应方 --------------------------------------------------------
    def _resolve_claim(self, state, actions: list[dict]) -> RiichiState:
        from_seat, kind = state.last_discard
        picks = {}
        for seat in state.claim_seats:
            legal = self._legal_claim(state, seat)
            name = self._pick(state, seat, actions)
            if name not in legal:
                name = self._fallback(state, seat)
            picks[seat] = name

        # 见逃即振听（本盘不再允许荣和）
        for seat in state.claim_seats:
            if HU in self._legal_claim(state, seat) and picks.get(seat) != HU:
                state = replace(state, furiten=self._set(state.furiten, seat, True))

        winners = [s for s in state.claim_seats if picks.get(s) == HU]
        if winners:
            if not state.cfg["multi_ron"]:
                order = [(from_seat + k) % 4 for k in range(1, 4)]
                winners = [next(s for s in order if s in winners)]
            return self._finish_win(state, winners, kind, False, from_seat,
                                    state.claim_mode == CLAIM_ROB_GANG)

        order = [(from_seat + k) % 4 for k in range(1, 4)]
        for wanted in (GANG, PENG):
            for s in order:
                if s not in state.claim_seats:
                    continue
                name = picks.get(s)
                if name in (wanted, wanted + OPAQUE_SUFFIX):
                    return self._apply_claim(state, s, name)
        for s in order:
            name = picks.get(s) or ""
            if name.startswith("CHI:"):
                return self._apply_claim(state, s, name)

        if state.claim_mode == CLAIM_ROB_GANG:
            gangger = from_seat
            nxt = replace(state, phase=PHASE_TURN, claim_seats=(), claim_mode="",
                          last_discard=None, to_act=gangger)
            nxt = self._draw(nxt, gangger, from_tail=True)
            return replace(nxt, to_act=gangger) if nxt.phase == PHASE_TURN else nxt
        nxt = replace(state, phase=PHASE_TURN, claim_seats=(), claim_mode="",
                      last_discard=None, to_act=(from_seat + 1) % 4)
        return self._draw(nxt, (from_seat + 1) % 4)

    def _apply_claim(self, state, seat: int, name: str) -> RiichiState:
        state = replace(state, ippatsu=(False, False, False, False))
        from_seat, kind = state.last_discard
        state = self._pop_river(state, from_seat, kind)
        want_opaque = name.endswith(OPAQUE_SUFFIX)
        base = name[:-len(OPAQUE_SUFFIX)] if want_opaque else name
        hand = list(state.hands[seat])
        trans = list(state.hand_transparent[seat])
        red = list(state.hand_red[seat])
        take_trans = not want_opaque

        if base.startswith("CHI:"):
            pair = _parse_action_tiles(base.split(":", 1)[1])
            if len(pair) != 2:
                return replace(state, tick=state.tick + 1)
            raw = [kind]
            flags = [state.last_discard_transparent]
            reds = [state.last_discard_red]
            for k in pair:
                taken = _take_tile(hand, trans, red, k, True)
                if taken is None:
                    return replace(state, tick=state.tick + 1)
                hand, trans, red, tf, rf = taken
                raw.append(k)
                flags.append(tf)
                reds.append(rf)
            ordered = sorted(zip(raw, flags, reds))
            group_kinds = tuple(x[0] for x in ordered)
            flags = [x[1] for x in ordered]
            reds = [x[2] for x in ordered]
            nxt = self._add_meld(state, seat, tuple(group_kinds), MELD_CHI, from_seat,
                                 tuple(flags), tuple(reds))
            hs, ts, rs = _sort3(hand, trans, red)
            return replace(
                nxt, tick=nxt.tick + 1,
                hands=self._set(nxt.hands, seat, hs),
                hand_transparent=self._set(nxt.hand_transparent, seat, ts),
                hand_red=self._set(nxt.hand_red, seat, rs),
                phase=PHASE_TURN, claim_seats=(), claim_mode="", last_discard=None,
                last_draw=None, last_draw_red=False, last_draw_transparent=True,
                last_draw_tail=False, last_draw_last=False, to_act=seat,
            )

        need = 3 if base == GANG else 2
        if hand.count(kind) < need:
            return replace(state, tick=state.tick + 1)
        flags = [state.last_discard_transparent]
        reds = [state.last_discard_red]
        for _ in range(need):
            taken = _take_tile(hand, trans, red, kind, take_trans)
            if taken is None:
                return replace(state, tick=state.tick + 1)
            hand, trans, red, tf, rf = taken
            flags.append(tf)
            reds.append(rf)
        hs, ts, rs = _sort3(hand, trans, red)
        mtype = MELD_GANG if base == GANG else MELD_PENG
        group = tuple([kind] * (need + 1))
        nxt = self._add_meld(state, seat, group, mtype, from_seat, tuple(flags), tuple(reds))
        nxt = replace(
            nxt, tick=nxt.tick + 1,
            hands=self._set(nxt.hands, seat, hs),
            hand_transparent=self._set(nxt.hand_transparent, seat, ts),
            hand_red=self._set(nxt.hand_red, seat, rs),
            phase=PHASE_TURN, claim_seats=(), claim_mode="", last_discard=None,
            last_draw=None, last_draw_red=False, last_draw_transparent=True,
            last_draw_tail=False, last_draw_last=False, to_act=seat,
        )
        if base == GANG:
            nxt = self._flip_dora(nxt)
            nxt = replace(nxt, kan_total=nxt.kan_total + 1)
            if nxt.kan_total >= MAX_KANS and max(self._kan_counts(nxt)) < MAX_KANS:
                return self._abort(nxt, "四杠散了")
            nxt = self._draw(nxt, seat, from_tail=True)
            return replace(nxt, to_act=seat) if nxt.phase == PHASE_TURN else nxt
        return nxt

    # --- 杠 ------------------------------------------------------------
    def _concealed_gang(self, state, seat: int, kind: int) -> RiichiState:
        state = replace(state, ippatsu=(False, False, False, False))
        hand = list(state.hands[seat])
        trans = list(state.hand_transparent[seat])
        red = list(state.hand_red[seat])
        if kind == state.joker_kind or hand.count(kind) < 4 or state.kan_total >= MAX_KANS:
            return replace(state, tick=state.tick + 1)
        flags, reds = [], []
        for _ in range(4):
            taken = _take_tile(hand, trans, red, kind, True)
            if taken is None:
                return replace(state, tick=state.tick + 1)
            hand, trans, red, tf, rf = taken
            flags.append(tf)
            reds.append(rf)
        nxt = self._add_meld(state, seat, (kind, kind, kind, kind), MELD_ANGANG, -1,
                             tuple(flags), tuple(reds))
        hs, ts, rs = _sort3(hand, trans, red)
        nxt = replace(
            nxt, tick=nxt.tick + 1,
            hands=self._set(nxt.hands, seat, hs),
            hand_transparent=self._set(nxt.hand_transparent, seat, ts),
            hand_red=self._set(nxt.hand_red, seat, rs),
            last_discard=None, last_draw=None, last_draw_red=False,
            last_draw_transparent=True, last_draw_tail=False, last_draw_last=False,
        )
        nxt = self._flip_dora(nxt)
        nxt = replace(nxt, kan_total=nxt.kan_total + 1)
        if nxt.kan_total >= MAX_KANS:
            return self._abort(nxt, "四杠散了")
        nxt = self._draw(nxt, seat, from_tail=True)
        return replace(nxt, to_act=seat) if nxt.phase == PHASE_TURN else nxt

    def _added_gang(self, state, seat: int, kind: int) -> RiichiState:
        state = replace(state, ippatsu=(False, False, False, False))
        hand = list(state.hands[seat])
        trans = list(state.hand_transparent[seat])
        red = list(state.hand_red[seat])
        taken = _take_tile(hand, trans, red, kind, True)
        if taken is None or state.kan_total >= MAX_KANS:
            return replace(state, tick=state.tick + 1)
        hand, trans, red, tf, rf = taken
        groups = [list(g) for g in state.melds[seat]]
        gflags = [list(f) for f in state.meld_transparent[seat]]
        greds = [list(r) for r in state.meld_red[seat]]
        types = list(state.meld_types[seat])
        idx = next((i for i, (g, t) in enumerate(zip(groups, types))
                    if t == MELD_PENG and g[0] == kind), -1)
        if idx < 0:
            return replace(state, tick=state.tick + 1)
        groups[idx] = groups[idx] + [kind]
        gflags[idx] = gflags[idx] + [tf]
        greds[idx] = greds[idx] + [rf]
        types[idx] = MELD_GANG
        hs, ts, rs = _sort3(hand, trans, red)
        nxt = replace(
            state, tick=state.tick + 1,
            hands=self._set(state.hands, seat, hs),
            hand_transparent=self._set(state.hand_transparent, seat, ts),
            hand_red=self._set(state.hand_red, seat, rs),
            melds=self._set(state.melds, seat, tuple(tuple(g) for g in groups)),
            meld_transparent=self._set(state.meld_transparent, seat,
                                       tuple(tuple(f) for f in gflags)),
            meld_red=self._set(state.meld_red, seat, tuple(tuple(r) for r in greds)),
            meld_types=self._set(state.meld_types, seat, tuple(types)),
            last_discard=None, last_draw=None, last_draw_red=False,
            last_draw_transparent=True, last_draw_tail=False, last_draw_last=False,
            to_act=-1,
        )
        nxt = self._flip_dora(nxt)
        nxt = replace(nxt, kan_total=nxt.kan_total + 1)
        if nxt.kan_total >= MAX_KANS:
            return self._abort(nxt, "四杠散了")
        robbers = tuple(
            s for s in range(4)
            if s != seat and not self._is_furiten(state, s)
            and self._can_win(nxt, s, kind, False, seat, True)
        )
        if robbers:
            return replace(nxt, phase=PHASE_CLAIM, claim_seats=robbers,
                           claim_mode=CLAIM_ROB_GANG, last_discard=(seat, kind),
                           last_discard_red=rf, last_discard_transparent=tf)
        nxt = self._draw(nxt, seat, from_tail=True)
        return replace(nxt, to_act=seat) if nxt.phase == PHASE_TURN else nxt

    def _flip_dora(self, state) -> RiichiState:
        return replace(state, dora_count=min(5, state.dora_count + 1))

    # --- 摸牌 ----------------------------------------------------------
    def _mark_red(self, state, kind: int) -> tuple[bool, RiichiState]:
        if kind not in (4, 13, 22):
            return False, state
        suit = kind // 9
        if suit >= int(state.cfg["red_fives"]):
            return False, state
        used = list(state.red_used)
        if used[suit] >= 1:
            return False, state
        used[suit] += 1
        return True, replace(state, red_used=tuple(used))

    def _draw(self, state, seat: int, from_tail: bool = False) -> RiichiState:
        if from_tail:
            pos = state.wall_tail - 1
            if pos < DEAD_START:
                return self._finish_draw(state, "岭上牌不足")
            kind = state.wall[pos]
            tflag = state.wall_transparent[pos]
            nxt = replace(state, wall_tail=pos)
            is_last = False
        else:
            if state.wall_pos >= DEAD_START:
                return self._finish_draw(state, "荒牌")
            pos = state.wall_pos
            kind = state.wall[pos]
            tflag = state.wall_transparent[pos]
            nxt = replace(state, wall_pos=pos + 1)
            is_last = nxt.wall_pos >= DEAD_START
        is_red, nxt = self._mark_red(nxt, kind)
        hand = list(nxt.hands[seat]) + [kind]
        trans = list(nxt.hand_transparent[seat]) + [tflag]
        red = list(nxt.hand_red[seat]) + [is_red]
        hs, ts, rs = _sort3(hand, trans, red)
        return replace(
            nxt, tick=nxt.tick + 1,
            hands=self._set(nxt.hands, seat, hs),
            hand_transparent=self._set(nxt.hand_transparent, seat, ts),
            hand_red=self._set(nxt.hand_red, seat, rs),
            phase=PHASE_TURN, to_act=seat, claim_seats=(), claim_mode="",
            last_draw=(seat, kind), last_draw_red=is_red, last_draw_transparent=tflag,
            last_draw_tail=from_tail, last_draw_last=is_last,
            temp_furiten=self._set(nxt.temp_furiten, seat, False),
        )

    # --- 结算 ----------------------------------------------------------
    def _evaluate_win(self, state, seat: int, win_kind: int, tsumo: bool,
                      from_seat: int = -1, rob: bool = False) -> dict | None:
        hand = list(state.hands[seat])
        if not tsumo:
            hand.append(win_kind)
        melds = state.melds[seat]
        types = state.meld_types[seat]
        shapes = decompose_all(tuple(hand), len(melds), state.joker_kind)
        if not shapes:
            return None
        hand_before = list(state.hands[seat]) if not tsumo else list(hand)
        if tsumo:
            hand_before.remove(win_kind)
        win_red = state.last_discard_red if not tsumo else False
        seat_wind = 27 + ((seat - state.dealer) % 4)
        round_wind = 27 + state.round_wind
        best = None
        best_key = None
        for shape in shapes:
            for wait in shape_waits(shape, win_kind):
                ctx = {
                    "seat_wind": seat_wind, "round_wind": round_wind,
                    "win_kind": win_kind, "ron": not tsumo, "tsumo": tsumo,
                    "riichi": bool(state.riichi[seat]),
                    "ippatsu": bool(state.ippatsu[seat]),
                    "after_gang": bool(tsumo and state.last_draw_tail),
                    "rob_gang": bool(rob),
                    "haitei": bool(tsumo and state.wall_pos >= DEAD_START),
                    "houtei": bool((not tsumo) and state.wall_pos >= DEAD_START),
                    "tenhou": bool(tsumo and seat == state.dealer
                                   and state.discard_total == 0 and not melds),
                    "chiihou": bool(tsumo and seat != state.dealer
                                    and state.discard_total == 0 and not melds),
                    "kuitan": bool(state.cfg["kuitan"]),
                    "double_yakuman": bool(state.cfg["double_yakuman"]),
                    "kokushi_13": (set(k for k in hand_before if k in KOKUSHI_SET)
                                   == KOKUSHI_SET),
                    "chuuren_9": _is_chuuren_base(hand_before),
                }
                yaku, yk, has = yaku_of(shape, melds, types, wait, ctx)
                if not has:
                    continue
                han = sum(h for _n, h in yaku)
                dora = self._count_dora(state, seat, hand, melds)
                aka = self._count_aka(state, seat, win_red, tsumo)
                ura = self._count_ura(state, hand, melds) if state.riichi[seat] else 0
                han += dora + aka + ura
                jk = state.joker_kind
                if jk is not None and any(k == jk for k in hand + [x for g in melds for x in g]):
                    # 含赖子的手牌一律按普通番封顶，役满也压回 cap 番（默认 8 = 倍满）
                    han = min(han, int(state.joker_han_cap))
                    yk = 0
                fu = fu_of(shape, melds, types, wait,
                           menzen=not any(t in (MELD_CHI, MELD_PENG, MELD_GANG) for t in types),
                           tsumo=tsumo, seat_wind=seat_wind, round_wind=round_wind,
                           ron=not tsumo, win_kind=win_kind)
                base = base_points(han, fu, yk)
                key = (yk, base, han, fu)
                if best_key is None or key > best_key:
                    best_key = key
                    best = {"seat": seat, "tile": win_kind, "tsumo": tsumo,
                            "from": from_seat, "rob": rob, "yaku": yaku,
                            "yakuman": yk, "han": han, "fu": fu, "base": base,
                            "dora": dora, "aka": aka, "ura": ura, "wait": wait}
        return best

    def _count_dora(self, state, seat: int, hand, melds) -> int:
        kinds = Counter(dora_kinds(self._dora_indicators(state)))
        n = 0
        jk = state.joker_kind
        for k in hand + [x for g in melds for x in g]:
            if jk is not None and k == jk:
                continue
            n += kinds.get(k, 0)
        return n

    def _count_aka(self, state, seat: int, win_red: bool, tsumo: bool) -> int:
        n = sum(1 for r in state.hand_red[seat] if r)
        n += sum(1 for flags in state.meld_red[seat] for r in flags if r)
        if not tsumo and win_red:
            n += 1
        return n

    def _count_ura(self, state, hand, melds) -> int:
        kinds = Counter(dora_kinds(self._ura_indicators(state)))
        jk = state.joker_kind
        n = 0
        for k in hand + [x for g in melds for x in g]:
            if jk is not None and k == jk:
                continue
            n += kinds.get(k, 0)
        return n

    def _pop_river(self, state, seat: int, kind: int) -> RiichiState:
        """鸣牌/荣和把牌从牌河取走，避免同一张物理牌同时算在河里和副露里。"""
        river = state.discards[seat]
        if not river or river[-1] != kind:
            return state
        return replace(
            state,
            discards=self._set(state.discards, seat, river[:-1]),
            discard_transparent=self._set(
                state.discard_transparent, seat,
                state.discard_transparent[seat][:-1]),
            discard_red=self._set(
                state.discard_red, seat, state.discard_red[seat][:-1]),
            discard_riichi=self._set(
                state.discard_riichi, seat, state.discard_riichi[seat][:-1]),
        )

    def _revert_bugang(self, state, seat: int, kind: int) -> RiichiState:
        groups = [list(g) for g in state.melds[seat]]
        types = list(state.meld_types[seat])
        gflags = [list(f) for f in state.meld_transparent[seat]]
        greds = [list(r) for r in state.meld_red[seat]]
        for i, (g, t) in enumerate(zip(groups, types)):
            if t == MELD_GANG and len(g) == 4 and g[0] == kind:
                groups[i] = g[:3]
                gflags[i] = gflags[i][:3]
                greds[i] = greds[i][:3]
                types[i] = MELD_PENG
                break
        return replace(
            state,
            melds=self._set(state.melds, seat, tuple(tuple(g) for g in groups)),
            meld_types=self._set(state.meld_types, seat, tuple(types)),
            meld_transparent=self._set(state.meld_transparent, seat,
                                       tuple(tuple(f) for f in gflags)),
            meld_red=self._set(state.meld_red, seat, tuple(tuple(r) for r in greds)),
            dora_count=max(1, state.dora_count - 1),
            kan_total=max(0, state.kan_total - 1),
        )

    def _finish_win(self, state, winners: list[int], kind: int, tsumo: bool,
                    from_seat: int, rob: bool) -> RiichiState:
        if rob:
            state = self._revert_bugang(state, from_seat, kind)
        results = []
        for w in winners:
            ev = self._evaluate_win(state, w, kind, tsumo, from_seat, rob)
            if ev is None:
                continue
            if tsumo:
                deltas = settle_payments(ev["base"], True, w, state.dealer, state.honba)
            else:
                deltas = ron_deltas(ev["base"], w, from_seat, state.dealer, state.honba)
            ev["deltas"] = deltas
            ev["points"] = deltas[w]
            results.append(ev)
        if not results:
            # 理论上不会发生：合法动作已校验有役
            return self._abort(state, "无役")

        scores = list(state.scores)
        for ev in results:
            for i in range(4):
                scores[i] += ev["deltas"][i]
        sticks = state.riichi_sticks
        if sticks:
            first = results[0]["seat"]
            scores[first] += 1000 * sticks
        entries = []
        for ev in results:
            entries.append({
                "seat": ev["seat"], "tile": tile_str(kind), "from": ev["from"],
                "tsumo": tsumo, "rob": rob,
                "label": "抢杠" if rob else ("自摸" if tsumo else "荣和"),
                "yaku": [list(y) for y in ev["yaku"]],
                "yakuman": ev["yakuman"], "han": ev["han"], "fu": ev["fu"],
                "points": ev["points"], "deltas": list(ev["deltas"]),
                "dora": ev["dora"], "aka": ev["aka"], "ura": ev["ura"],
            })
        label = "chankan" if rob else ("tsumo" if tsumo else "ron")
        return replace(
            state, tick=state.tick + 1,
            scores=tuple(scores), riichi_sticks=0,
            phase=PHASE_OVER, to_act=-1, claim_seats=(), claim_mode="",
            last_win=tuple(entries),
            last_result=(state.hand_no, label, tuple(entries), None),
            last_discard=None,
        )

    def _finish_draw(self, state, reason: str) -> RiichiState:
        ready = [i for i in range(4)
                 if waiting_riichi(tuple(state.hands[i]), len(state.melds[i]),
                                   state.joker_kind)]
        noten = [i for i in range(4) if i not in ready]
        deltas = [0, 0, 0, 0]
        if state.cfg["noten_penalty"] and ready and noten:
            total = 3000
            pay = total // len(noten)
            pay_rem = total - pay * len(noten)
            recv = total // len(ready)
            recv_rem = total - recv * len(ready)
            for idx, i in enumerate(noten):
                deltas[i] -= pay + (1 if idx < pay_rem else 0)
            for idx, i in enumerate(ready):
                deltas[i] += recv + (1 if idx < recv_rem else 0)
        scores = [state.scores[i] + deltas[i] for i in range(4)]
        detail = {"ready": ready, "deltas": deltas, "reason": reason}
        return replace(
            state, tick=state.tick + 1,
            scores=tuple(scores),
            phase=PHASE_OVER, to_act=-1, claim_seats=(), claim_mode="",
            last_result=(state.hand_no, reason, (), detail),
        )

    def _abort(self, state, reason: str) -> RiichiState:
        detail = {"ready": [], "deltas": [0, 0, 0, 0], "reason": reason, "abort": True}
        return replace(
            state, tick=state.tick + 1,
            phase=PHASE_OVER, to_act=-1, claim_seats=(), claim_mode="",
            last_result=(state.hand_no, reason, (), detail),
        )

    def _close_match(self, state) -> RiichiState:
        """终局：供托按 1000 一份还给当前最高点，保证四家总和回到 100000。"""
        scores = list(state.scores)
        if state.riichi_sticks:
            top = max(range(4), key=lambda i: scores[i])
            scores[top] += 1000 * state.riichi_sticks
        return replace(state, scores=tuple(scores), riichi_sticks=0,
                       match_done=True, phase=PHASE_OVER, to_act=-1)

    def _ready_next(self, state: RiichiState, actions: list[dict]) -> RiichiState:
        """本盘结束后的准备门：四家都交 READY 才开下一盘，避免观战/agent 被直接切走。"""
        ready = list(state.next_ready)
        for seat in range(4):
            if self._pick(state, seat, actions) == READY:
                ready[seat] = True
        nxt = replace(state, tick=state.tick + 1, next_ready=tuple(ready))
        if all(ready):
            return self._advance(nxt)
        return nxt

    def _advance(self, state) -> RiichiState:
        if state.match_done:
            return state
        if any(s < 0 for s in state.scores):
            return self._close_match(state)
        if state.hand_no >= int(state.cfg["max_hands"]):
            return self._close_match(state)
        hno, label, wins, liuju = state.last_result or (state.hand_no, "", (), None)
        dealer = state.dealer
        honba = state.honba
        if wins:
            renchan = any(w["seat"] == dealer for w in wins)
            honba = honba + 1 if renchan else 0
        elif liuju and liuju.get("abort"):
            renchan = True
            honba += 1
        elif liuju:
            renchan = dealer in liuju.get("ready", [])
            honba += 1
        else:
            renchan = True
            honba += 1
        if not renchan:
            dealer = (dealer + 1) % 4
        next_no = state.hand_no + 1
        return self._new_hand(replace(
            state, hand_no=next_no, dealer=dealer, honba=honba,
            round_wind=(next_no - 1) // 4,
            phase=PHASE_TURN, to_act=dealer, match_done=False,
        ))

    # --- 小工具 --------------------------------------------------------
    @staticmethod
    def _set(tup: tuple, idx: int, value) -> tuple:
        out = list(tup)
        out[idx] = value
        return tuple(out)

    def _add_meld(self, state, seat: int, group: tuple, mtype: str, from_seat: int,
                  flags: tuple, reds: tuple) -> RiichiState:
        melds = list(state.melds[seat]) + [group]
        types = list(state.meld_types[seat]) + [mtype]
        froms = list(state.meld_from[seat]) + [from_seat]
        fl = list(state.meld_transparent[seat]) + [tuple(bool(t) for t in flags)]
        rd = list(state.meld_red[seat]) + [tuple(bool(r) for r in reds)]
        return replace(
            state,
            melds=self._set(state.melds, seat, tuple(tuple(g) for g in melds)),
            meld_types=self._set(state.meld_types, seat, tuple(types)),
            meld_from=self._set(state.meld_from, seat, tuple(froms)),
            meld_transparent=self._set(state.meld_transparent, seat, tuple(fl)),
            meld_red=self._set(state.meld_red, seat, tuple(rd)),
        )


# ---------------------------------------------------------------- 小工具（模块级）
def _sort3(kinds, trans, reds):
    triples = sorted(zip(kinds, trans, reds), key=lambda x: x[0])
    return (tuple(t[0] for t in triples),
            tuple(bool(t[1]) for t in triples),
            tuple(bool(t[2]) for t in triples))


def _take_tile(hand, trans, red, kind: int, want_transparent: bool = True):
    idxs = [i for i, k in enumerate(hand) if k == kind]
    if not idxs:
        return None
    pick = next((i for i in idxs if bool(trans[i]) == want_transparent), idxs[0])
    h = list(hand)
    t = list(trans)
    r = list(red)
    tflag = bool(t[pick])
    rflag = bool(r[pick])
    h.pop(pick)
    t.pop(pick)
    r.pop(pick)
    return h, t, r, tflag, rflag


def _chi_pairs(hand, kind: int) -> list[tuple[int, int]]:
    suit = _suit_of(kind)
    if suit < 0:
        return []
    rank = kind % 9
    cnt = Counter(hand)
    out = []
    for start in (rank - 2, rank - 1, rank):
        if not 0 <= start <= 6:
            continue
        seq = [suit * 9 + start + i for i in range(3)]
        if kind not in seq:
            continue
        need = [k for k in seq if k != kind]
        if all(cnt.get(k, 0) >= 1 for k in need):
            out.append(tuple(need))
    return out


def _parse_action_tiles(raw: str) -> list[int]:
    out = []
    i = 0
    while i < len(raw):
        if raw[i] in "123456789" and i + 1 < len(raw):
            out.append(parse_tile(raw[i:i + 2]))
            i += 2
        else:
            out.append(parse_tile(raw[i]))
            i += 1
    return out


def _is_chuuren_base(hand) -> bool:
    if len(hand) != 13:
        return False
    suits = {_suit_of(k) for k in hand}
    if len(suits) != 1 or -1 in suits:
        return False
    s = next(iter(suits))
    c = Counter(hand)
    base = {0: 3, 1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 1, 7: 1, 8: 3}
    return all(c.get(s * 9 + r, 0) == base[r] for r in range(9))
