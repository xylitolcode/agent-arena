"""斗地主（三人 · 54 张 · 叫分定地主 · 炸弹/春天翻倍）：隐藏信息 + 轮流出牌。

平台薄内核六方法实现（duck-typed，不 import 平台层，纯标准库）：
  init / observe / step / result / is_terminal / hash

规则取舍（写死在引擎里，题面/提示词同步）：
  - 三人fixed：54 张（52 + 大小王），每人 17 张，底牌 3 张。
  - 叫分：一轮定地主，每人一次机会，叫 0/1/2/3；0 为不叫，其余必须高于当前最高；
    叫到 3 分立即结束叫分。三人全不叫则重发（最多 max_redeals 次，仍无人叫则
    强制首个叫分者以 1 分当地主，避免死循环）。
  - 地主拿底牌（公开），先出；出完手牌即本局结束。
  - 牌型：单/对/三/三带一/三带二/顺子(5+，不含 2 与王)/连对(3+ 对，不含 2 与王)/
    飞机(2+ 连续三张，可带单/带对，不含 2 与王)/四带二(两单或两对)/炸弹/王炸。
    带牌不参与大小比较，只比主牌；顺子类只比最高张与长度。
  - 炸弹、王炸每次 ×2；春天（地主出完、两农民一张没出）与反春天（农民出完、
    地主只出过一手）×2。结算：unit = 叫分 × 倍率，地主赢 +2unit / 农民各 -unit，
    反之亦然。
  - 一局比赛打 max_hands 局，累计分定胜负；超 max_ticks 直接收局。
  - 非法动作兜底：叫分阶段叫 0；出牌阶段能过就过，否则出最小单张。

牌用 3..17 整数表示点数：3..14 = 3..A，15 = 2，16 = 小王，17 = 大王。
字符串形如 "3"、"T"、"2"、"x"（小王）、"X"（大王）；一手牌按点数字符串给出，
如 "TJQKA"（10 到 A 的顺子）、"3335"（三带一）。
花色不参与任何规则，所以同点数牌完全等价。
"""
from __future__ import annotations

import hashlib
import random
from collections import Counter
from dataclasses import dataclass, replace

RANK_CHARS = {
    3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9", 10: "T",
    11: "J", 12: "Q", 13: "K", 14: "A", 15: "2", 16: "x", 17: "X",
}
CHAR_RANKS = {v: k for k, v in RANK_CHARS.items()}
_MAX_CHAIN_RANK = 14          # 顺子/连对/飞机最高到 A，不含 2 与王

BID, PLAY, OVER = "bid", "play", "over"

SINGLE = "single"
PAIR = "pair"
TRIPS = "trips"
TRIPS1 = "trips1"
TRIPS2 = "trips2"
STRAIGHT = "straight"
PAIRS = "pairs"
PLANE = "plane"
PLANE1 = "plane1"
PLANE2 = "plane2"
FOUR2 = "four2"
FOUR22 = "four22"
BOMB = "bomb"
ROCKET = "rocket"

KIND_ORDER = {
    SINGLE: 0, PAIR: 1, TRIPS: 2, TRIPS1: 3, TRIPS2: 4, STRAIGHT: 5, PAIRS: 6,
    PLANE: 7, PLANE1: 8, PLANE2: 9, FOUR2: 10, FOUR22: 11, BOMB: 12, ROCKET: 13,
}

PASS = "PASS"
STAY = "STAY"


# ---------------------------------------------------------------- 牌面工具

def card_str(rank: int) -> str:
    return RANK_CHARS[rank]


def cards_str(cards) -> str:
    """一手牌 -> 点数字符串（降序，方便人看）。"""
    return "".join(RANK_CHARS[r] for r in sorted(cards, reverse=True))


def parse_cards(text: str) -> tuple[int, ...]:
    """点数字符串 -> 升序点数元组。大小写区分：x 小王、X 大王。"""
    out: list[int] = []
    for ch in (text or "").strip():
        if ch in CHAR_RANKS:
            out.append(CHAR_RANKS[ch])
        elif ch.upper() in CHAR_RANKS:
            out.append(CHAR_RANKS[ch.upper()])
        else:
            raise ValueError(f"非法牌字符: {ch!r}")
    return tuple(sorted(out))


def _consecutive(ranks: list[int]) -> bool:
    return all(ranks[i + 1] - ranks[i] == 1 for i in range(len(ranks) - 1))


def _chain_tops(cnt: dict[int, int], width: int, need: int) -> list[int]:
    """所有「width 个连续点数、每个至少 need 张」的最高张。caller 保证不在 2/王 上。"""
    tops: list[int] = []
    for start in range(3, _MAX_CHAIN_RANK - width + 2):
        if all(cnt.get(start + i, 0) >= need for i in range(width)):
            tops.append(start + width - 1)
    return tops


# ---------------------------------------------------------------- 牌型识别
# Combo = (kind, main, size)：main 是比大小用的主牌点数，size 是张数。

def classify(cards) -> tuple[str, int, int] | None:
    """识别一手牌的牌型；不合法返回 None。"""
    cards = tuple(sorted(cards))
    n = len(cards)
    if n == 0:
        return None
    cnt = Counter(cards)
    ranks = sorted(cnt)
    counts = [cnt[r] for r in ranks]

    if n == 2 and cnt.get(16, 0) == 1 and cnt.get(17, 0) == 1:
        return (ROCKET, 17, 2)
    if n == 4 and len(ranks) == 1:
        return (BOMB, ranks[0], 4)
    if n == 1:
        return (SINGLE, ranks[0], 1)
    if n == 2 and counts == [2]:
        return (PAIR, ranks[0], 2)
    if n == 3 and counts == [3]:
        return (TRIPS, ranks[0], 3)
    if n == 4 and sorted(counts) == [1, 3]:
        return (TRIPS1, ranks[counts.index(3)], 4)
    if n == 5 and sorted(counts) == [2, 3]:
        return (TRIPS2, ranks[counts.index(3)], 5)
    if n == 6 and 4 in counts:
        return (FOUR2, ranks[counts.index(4)], 6)
    if n == 8 and 4 in counts and sorted(c for c in counts if c != 4) == [2, 2]:
        return (FOUR22, ranks[counts.index(4)], 8)

    chain_ok = bool(ranks) and ranks[-1] <= _MAX_CHAIN_RANK and _consecutive(ranks)
    if n >= 5 and chain_ok and all(c == 1 for c in counts):
        return (STRAIGHT, ranks[-1], n)
    if n >= 6 and n % 2 == 0 and chain_ok and all(c == 2 for c in counts):
        return (PAIRS, ranks[-1], n)
    if n >= 6 and n % 3 == 0 and chain_ok and all(c == 3 for c in counts):
        return (PLANE, ranks[-1], n)

    # 飞机带单：width 个连续三张 + width 张任意单牌（张数 4*width）
    if n >= 8 and n % 4 == 0:
        width = n // 4
        tops = _chain_tops(cnt, width, 3)
        if tops:
            return (PLANE1, max(tops), n)
    # 飞机带对：width 个连续三张 + width 个对子（张数 5*width）
    if n >= 10 and n % 5 == 0:
        width = n // 5
        for top in sorted(_chain_tops(cnt, width, 3), reverse=True):
            rest = Counter(cards)
            for i in range(width):
                rest[top - i] -= 3
                if rest[top - i] <= 0:
                    rest.pop(top - i, None)
            if len(rest) == width and all(c == 2 for c in rest.values()):
                return (PLANE2, top, n)
    return None


def is_bomb(combo) -> bool:
    return combo is not None and combo[0] in (BOMB, ROCKET)


def can_beat(new, old) -> bool:
    """new 能否压过 old（old 为 None 表示自由出牌）。"""
    if new is None:
        return False
    if old is None:
        return True
    nk, nm, ns = new
    ok, om, os_ = old
    if nk == ROCKET:
        return ok != ROCKET
    if ok == ROCKET:
        return False
    if nk == BOMB and ok != BOMB:
        return True
    if ok == BOMB and nk != BOMB:
        return False
    return nk == ok and ns == os_ and nm > om


# ---------------------------------------------------------------- 合法出牌枚举

def _kicker_sets(rest: Counter, need: int, groups: int = 1):
    """从 rest 里挑 need 组、每组 groups 张同点数，返回点数组合的迭代器（升序去重）。"""
    out: list[tuple[int, ...]] = []
    pool = [r for r in sorted(rest) if rest[r] >= groups]
    def walk(start: int, picked: list[int]):
        if len(picked) == need:
            out.append(tuple(sorted(picked)))
            return
        for i in range(start, len(pool)):
            picked.append(pool[i])
            walk(i + 1, picked)
            picked.pop()
    walk(0, [])
    return out


def legal_plays(hand, must_beat=None, limit: int = 4000) -> list[tuple[int, ...]]:
    """手牌里所有能出的牌组（压 must_beat 时只留压得过的）。返回升序点数元组列表。"""
    cnt = Counter(hand)
    ranks = sorted(cnt)
    found: dict[tuple[int, ...], tuple[str, int, int]] = {}
    only = None if must_beat is None else must_beat[0]
    want_size = None if must_beat is None else must_beat[2]

    def add(cards):
        key = tuple(sorted(cards))
        if key in found:
            return
        combo = classify(key)
        if combo is None or not can_beat(combo, must_beat):
            return
        found[key] = combo

    def singles() -> list[tuple[int, ...]]:
        return [(r,) for r in ranks]

    def pairs() -> list[tuple[int, ...]]:
        return [(r, r) for r in ranks if cnt[r] >= 2]

    def trips() -> list[tuple[int, ...]]:
        return [(r, r, r) for r in ranks if cnt[r] >= 3]

    def bombs() -> list[tuple[int, ...]]:
        out = [(r, r, r, r) for r in ranks if cnt[r] == 4]
        if cnt.get(16, 0) and cnt.get(17, 0):
            out.append((16, 17))
        return out

    def gen_trips1():
        for t in ranks:
            if cnt[t] < 3:
                continue
            for k in ranks:
                if k == t and cnt[k] < 4:
                    continue
                if k == t and cnt[k] >= 4:
                    continue          # 四张同点还是炸弹，别当带牌拆
                add(tuple([t, t, t, k]))

    def gen_trips2():
        for t in ranks:
            if cnt[t] < 3:
                continue
            for p in ranks:
                if p == t or cnt[p] < 2:
                    continue
                add(tuple([t, t, t, p, p]))

    def gen_straights():
        for width in range(5, 13):
            for top in _chain_tops(cnt, width, 1):
                add(tuple(range(top - width + 1, top + 1)))

    def gen_pairs_chain():
        for width in range(3, 11):
            for top in _chain_tops(cnt, width, 2):
                body: list[int] = []
                for i in range(width):
                    body += [top - i, top - i]
                add(tuple(body))

    def gen_planes():
        for width in range(2, 7):
            for top in _chain_tops(cnt, width, 3):
                body: list[int] = []
                for i in range(width):
                    body += [top - i] * 3
                if len(body) + width <= 20:
                    add(tuple(body))                       # 纯飞机
                rest = Counter(hand)
                for i in range(width):
                    rest[top - i] -= 3
                    if rest[top - i] <= 0:
                        rest.pop(top - i, None)
                # 带单：从剩余里挑 width 张
                if sum(rest.values()) >= width:
                    for kick in _kicker_sets(rest, width, 1):
                        cards = list(body)
                        for r in kick:
                            cards.append(r)
                        add(tuple(cards))
                # 带对：从剩余里挑 width 个对子
                if len([r for r in rest if rest[r] >= 2]) >= width:
                    for kick in _kicker_sets(rest, width, 2):
                        cards = list(body)
                        for r in kick:
                            cards += [r, r]
                        add(tuple(cards))

    def gen_four2():
        for f in ranks:
            if cnt[f] != 4:
                continue
            rest = Counter(hand)
            del rest[f]
            pool = sorted(rest.elements())
            for i in range(len(pool)):
                for j in range(i + 1, len(pool)):
                    add(tuple([f, f, f, f, pool[i], pool[j]]))

    def gen_four22():
        for f in ranks:
            if cnt[f] != 4:
                continue
            rest = Counter(hand)
            del rest[f]
            pr = [r for r in sorted(rest) if rest[r] >= 2]
            for i in range(len(pr)):
                for j in range(i + 1, len(pr)):
                    add(tuple([f, f, f, f, pr[i], pr[i], pr[j], pr[j]]))

    table = {
        SINGLE: lambda: [add(c) for c in singles()],
        PAIR: lambda: [add(c) for c in pairs()],
        TRIPS: lambda: [add(c) for c in trips()],
        TRIPS1: gen_trips1,
        TRIPS2: gen_trips2,
        STRAIGHT: gen_straights,
        PAIRS: gen_pairs_chain,
        PLANE: gen_planes,
        PLANE1: gen_planes,
        PLANE2: gen_planes,
        FOUR2: gen_four2,
        FOUR22: gen_four22,
    }
    if only is None:
        for kind in (SINGLE, PAIR, TRIPS, TRIPS1, TRIPS2, STRAIGHT, PAIRS,
                     PLANE, PLANE1, PLANE2, FOUR2, FOUR22):
            table[kind]()
    elif only in table:
        table[only]()
    if only not in (BOMB, ROCKET):
        for c in bombs():
            add(c)

    out = [k for k, c in found.items() if want_size is None or c[2] == want_size or is_bomb(c)]
    out.sort(key=lambda cards: (len(cards), KIND_ORDER[classify(cards)[0]],
                                classify(cards)[1], cards))
    return out[:limit] if limit and len(out) > limit else out


# ---------------------------------------------------------------- 叫分强弱

def hand_strength(hand) -> int:
    """叫分用的粗评分：王/2/炸弹各给权重，顺子连对加分。仅供 bot 与提示词参考。"""
    cnt = Counter(hand)
    score = 0
    if cnt.get(17, 0):
        score += 6
    if cnt.get(16, 0):
        score += 4
    if cnt.get(17, 0) and cnt.get(16, 0):
        score += 4
    score += cnt.get(15, 0) * 2
    score += cnt.get(14, 0)
    score += sum(6 for r in cnt if cnt[r] == 4)
    score += sum(2 for r in cnt if 3 <= r <= 14 and cnt[r] == 3)
    return score


# ---------------------------------------------------------------- 状态

@dataclass(frozen=True)
class DdzState:
    """不可变局面：所有字段定长元组，step 返回新对象。"""
    tick: int
    hand_no: int
    max_hands: int
    max_ticks: int
    phase: str
    hands: tuple[tuple[int, ...], ...]
    bottom: tuple[int, ...]
    landlord: int
    base: int                      # 叫分（结算底分）
    mult: int                     # 倍率（炸弹/春天）
    bid: int                      # 当前最高叫分
    bidder: int
    bids: tuple[int, ...]         # 每人叫分，-1 未叫
    bid_seq: int                  # 已叫分人数
    first_bid: int                # 本局首个叫分者
    to_act: int
    must_beat: tuple | None       # 桌上待压的牌型 (kind, main, size)
    trick_leader: int             # 本轮先出者
    passes: int                   # 本轮连续过牌数
    last_play: tuple | None       # (seat, cards tuple)
    played: tuple[int, ...]       # 每家出牌手数（春天判定）
    bombs: int
    scores: tuple[int, ...]
    deal_nonce: int
    last_result: tuple | None
    match_done: bool
    seed: int


class Doudizhu:
    """三人斗地主内核。"""

    # --- 1) 开局 ---
    def init(self, seed: int, config: dict, seats: int) -> DdzState:
        if seats != 3:
            raise ValueError(f"斗地主是三人局，收到 seats={seats}")
        cfg = {
            "max_hands": int(config.get("max_hands", 6)),
            "max_ticks": int(config.get("max_ticks", 900)),
            "max_redeals": int(config.get("max_redeals", 5)),
        }
        base = DdzState(
            tick=0, hand_no=0, max_hands=max(1, cfg["max_hands"]),
            max_ticks=max(1, cfg["max_ticks"]),
            phase=BID, hands=((), (), ()), bottom=(),
            landlord=-1, base=0, mult=1,
            bid=0, bidder=-1, bids=(-1, -1, -1), bid_seq=0, first_bid=0,
            to_act=0, must_beat=None, trick_leader=-1, passes=0, last_play=None,
            played=(0, 0, 0), bombs=0, scores=(0, 0, 0),
            deal_nonce=0, last_result=None, match_done=False, seed=seed,
        )
        return self._deal(base, 0)

    # --- 2) 观察（只给本座手牌） ---
    def observe(self, state: DdzState, seat: int) -> dict:
        if seat < 0 or seat > 2:
            seat = 0
        your_turn = (not state.match_done) and state.to_act == seat
        legal = self._legal(state, seat) if your_turn else [STAY]
        hand = list(state.hands[seat])
        players = []
        for i in range(3):
            role = ("landlord" if i == state.landlord else "farmer") if state.landlord >= 0 else ""
            players.append({
                "seat": i,
                "role": role,
                "landlord": i == state.landlord,
                "cards_left": len(state.hands[i]),
                "played": state.played[i],
                "score": state.scores[i],
                "finished": len(state.hands[i]) == 0,
            })
        last_play = None
        if state.last_play is not None:
            pseat, pcards = state.last_play
            combo = classify(pcards)
            last_play = {
                "seat": pseat,
                "cards": [card_str(c) for c in sorted(pcards, reverse=True)],
                "type": combo[0] if combo else "",
                "main": combo[1] if combo else 0,
                "size": len(pcards),
            }
        must = None
        if state.must_beat is not None:
            must = {"type": state.must_beat[0], "main": state.must_beat[1],
                    "size": state.must_beat[2]}
        last_result = None
        if state.last_result is not None:
            (hno, landlord, winners, label, deltas, reveal, mult, unit) = state.last_result
            last_result = {
                "hand_no": hno,
                "landlord": landlord,
                "winners": list(winners),
                "label": label,
                "deltas": list(deltas),
                "mult": mult,
                "unit": unit,
                "reveal": [[card_str(c) for c in sorted(h, reverse=True)] for h in reveal],
            }
        visible = {
            "phase": state.phase,
            "hand_no": state.hand_no,
            "max_hands": state.max_hands,
            "bid": state.bid,
            "bidder": state.bidder,
            "bids": list(state.bids),
            "bid_seq": state.bid_seq,
            "first_bid": state.first_bid,
            "landlord": state.landlord,
            "base": state.base,
            "mult": state.mult,
            "bottom": [card_str(c) for c in state.bottom] if state.landlord >= 0 else [],
            "to_act": state.to_act,
            "turn": state.to_act,
            "must_beat": must,
            "last_play": last_play,
            "trick_leader": state.trick_leader,
            "passes": state.passes,
            "bombs": state.bombs,
            "players": players,
            "last_result": last_result,
            "match_done": state.match_done,
            "size": 0,
            "food": [],
        }
        return {
            "tick": state.tick,
            "you": {
                "seat": seat,
                "hand": [card_str(c) for c in sorted(hand, reverse=True)],
                "role": ("landlord" if seat == state.landlord else "farmer")
                if state.landlord >= 0 else "",
                "cards_left": len(hand),
                "your_turn": your_turn,
                "can_pass": state.phase == PLAY and state.must_beat is not None and your_turn,
                "hand_power": hand_strength(hand) if hand else 0,
            },
            "visible": visible,
            "legal_actions": legal,
        }

    # --- 3) 推进一步 ---
    def step(self, state: DdzState, actions: list[dict]) -> DdzState:
        if state.match_done or state.phase == OVER:
            return state
        seat = state.to_act
        act = actions[seat] if seat < len(actions) else None
        name = act.get("action") if isinstance(act, dict) else None
        legal = self._legal(state, seat)
        if name not in legal:
            name = self._fallback(state, seat, legal)
        if state.phase == BID:
            return self._apply_bid(state, seat, name)
        return self._apply_play(state, seat, name)

    # --- 4) 结算 ---
    def result(self, state: DdzState) -> dict:
        scores = list(state.scores)
        best = max(scores)
        tops = [i for i, s in enumerate(scores) if s == best]
        if len(tops) == len(scores):
            outcome, winner = "draw", -1
        else:
            outcome = "win" if 0 in tops else "loss"
            winner = tops[0] if len(tops) == 1 else -1
        # winner 是给 n>2 座位用的：平台按分数/winner 判名次
        return {"scores": scores, "outcome": outcome, "winner": winner}

    # --- 5) 终局 ---
    def is_terminal(self, state: DdzState) -> bool:
        return state.match_done

    # --- 6) 指纹 ---
    def hash(self, state: DdzState) -> str:
        payload = (
            state.tick, state.hand_no, state.phase, state.hands, state.bottom,
            state.landlord, state.base, state.mult, state.bid, state.bidder, state.bids,
            state.bid_seq, state.to_act, state.must_beat, state.trick_leader, state.passes,
            state.last_play, state.played, state.bombs, state.scores, state.deal_nonce,
            state.last_result, state.match_done,
        )
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # --- 发牌 ---------------------------------------------------------
    def _deal(self, state: DdzState, nonce: int) -> DdzState:
        rng = random.Random((state.seed * 1_000_003) ^ (state.hand_no * 7919)
                            ^ (nonce * 104_729) ^ 0xD0D2)
        deck: list[int] = []
        for r in range(3, 16):
            deck += [r] * 4
        deck += [16, 17]
        rng.shuffle(deck)
        hands = tuple(tuple(sorted(deck[i * 17:(i + 1) * 17])) for i in range(3))
        bottom = tuple(sorted(deck[51:54]))
        first = state.hand_no % 3
        return replace(
            state, phase=BID, hands=hands, bottom=bottom, landlord=-1, base=0, mult=1,
            bid=0, bidder=-1, bids=(-1, -1, -1), bid_seq=0, first_bid=first,
            to_act=first, must_beat=None, trick_leader=-1, passes=0, last_play=None,
            played=(0, 0, 0), bombs=0, deal_nonce=nonce,
            last_result=state.last_result, match_done=False,
        )

    # --- 叫分 ---------------------------------------------------------
    def _apply_bid(self, state: DdzState, seat: int, name: str) -> DdzState:
        value = int(name.split(":", 1)[1])
        bids = list(state.bids)
        bids[seat] = value
        bid, bidder, seq = state.bid, seat, state.bid_seq + 1
        if value > bid:
            bid, bidder = value, seat
        nxt = replace(state, tick=state.tick + 1, bids=tuple(bids), bid=bid,
                      bidder=bidder, bid_seq=seq)
        if value == 3 or seq >= 3:
            if bid == 0:
                # 全不叫：重发；重发太多次就强制第一个叫分者以 1 分当地主
                if state.deal_nonce + 1 >= 5:
                    return self._settle_landlord(
                        replace(nxt, bid=1, bidder=nxt.first_bid, base=1), nxt.first_bid, 1)
                return self._deal(replace(nxt, last_result=state.last_result), state.deal_nonce + 1)
            return self._settle_landlord(nxt, bidder, bid)
        return replace(nxt, to_act=(seat + 1) % 3)

    def _settle_landlord(self, state: DdzState, seat: int, base: int) -> DdzState:
        hands = list(state.hands)
        hands[seat] = tuple(sorted(hands[seat] + state.bottom))
        return replace(
            state, phase=PLAY, hands=tuple(hands), landlord=seat, base=base, mult=1,
            to_act=seat, must_beat=None, trick_leader=seat, passes=0, last_play=None,
            bids=state.bids, bid=base, bidder=seat,
        )

    # --- 出牌 ---------------------------------------------------------
    def _apply_play(self, state: DdzState, seat: int, name: str) -> DdzState:
        if name == PASS:
            passes = state.passes + 1
            nxt = replace(state, tick=state.tick + 1, passes=passes)
            if passes >= 2:
                # 两家都过：本轮结束，先出者重新领出
                return replace(nxt, to_act=state.trick_leader, must_beat=None,
                               passes=0, last_play=None)
            return replace(nxt, to_act=(seat + 1) % 3)

        cards = parse_cards(name.split(":", 1)[1])
        combo = classify(cards)
        hand = Counter(state.hands[seat])
        hand.subtract(cards)
        if any(v < 0 for v in hand.values()):
            raise ValueError("出牌不在自己手里")     # 上层已按 legal 校验，走到这里说明内核有 bug
        new_hand = tuple(sorted(hand.elements()))
        hands = list(state.hands)
        hands[seat] = new_hand
        played = list(state.played)
        played[seat] += 1
        mult, bombs = state.mult, state.bombs
        if is_bomb(combo):
            bombs += 1
            mult *= 2
        nxt = replace(
            state, tick=state.tick + 1, hands=tuple(hands), played=tuple(played),
            must_beat=combo, trick_leader=seat, passes=0,
            last_play=(seat, tuple(sorted(cards))), mult=mult, bombs=bombs,
        )
        if not new_hand:
            return self._finish_hand(nxt, seat)
        return replace(nxt, to_act=(seat + 1) % 3)

    def _finish_hand(self, state: DdzState, winner: int) -> DdzState:
        landlord = state.landlord
        landlord_won = winner == landlord
        mult = state.mult
        farmers = [i for i in range(3) if i != landlord]
        label = "normal"
        if landlord_won and all(state.played[i] == 0 for i in farmers):
            mult *= 2
            label = "spring"
        if (not landlord_won) and state.played[landlord] <= 1:
            mult *= 2
            label = "anti-spring"
        unit = state.base * mult
        deltas = [0, 0, 0]
        if landlord_won:
            deltas[landlord] = 2 * unit
            for i in farmers:
                deltas[i] = -unit
            winners = [landlord]
        else:
            deltas[landlord] = -2 * unit
            for i in farmers:
                deltas[i] = unit
            winners = farmers
        scores = tuple(state.scores[i] + deltas[i] for i in range(3))
        reveal = tuple(tuple(h) for h in state.hands)
        last_result = (state.hand_no, landlord, tuple(winners), label,
                       tuple(deltas), reveal, mult, unit)
        done = (state.hand_no + 1 >= state.max_hands) or state.tick >= state.max_ticks
        nxt = replace(state, phase=OVER, scores=scores, last_result=last_result,
                      match_done=done, to_act=winner, must_beat=None, last_play=None,
                      passes=0)
        if done:
            return nxt
        return self._deal(replace(nxt, hand_no=state.hand_no + 1), 0)

    # --- 合法动作/兜底 -------------------------------------------------
    def _legal(self, state: DdzState, seat: int) -> list[str]:
        if state.match_done or state.phase == OVER or seat != state.to_act:
            return [STAY]
        if state.phase == BID:
            return [f"BID:{v}" for v in range(0, 4) if v == 0 or v > state.bid]
        must = state.must_beat
        plays = legal_plays(state.hands[seat], must)
        out = ["PLAY:" + cards_str(c) for c in plays]
        if must is not None:
            out.insert(0, PASS)
        return out

    def _fallback(self, state: DdzState, seat: int, legal: list[str]) -> str:
        if state.phase == BID:
            return "BID:0"
        if PASS in legal:
            return PASS
        hand = state.hands[seat]
        if not hand:
            return PASS
        return "PLAY:" + card_str(min(hand))
