"""五张梭哈（Five-Card Stud / Showhand，2~3 人）：2 暗 3 明、四轮下注、摊牌比牌。

平台薄内核六方法实现（duck-typed，不 import 平台层、不 import 其它游戏包，纯标准库）：
  init / observe / step / result / is_terminal / hash

规则：
  - 每人 5 张：第 1 张暗、第 2~4 张明、第 5 张暗（标准 five-card stud）。
  - 四轮下注，每轮由**明牌最大者**先说话（同点数按花色 s>h>d>c，再同按庄家左手顺位）。
  - 无限注，动作固定词表：FOLD / CHECK / CALL / RAISE:{min,half,pot,allin} / STAY，
    下注不传筹码数，只挑档位，金额由引擎算（动作空间有限、可复现、Agent 好写）。
  - 每人开局交 ante（默认 1），无盲注；最小加注单位 min_bet（默认 2）。
  - 一局多手，打到有人筹码清零或满 max_hands 手；结算按最终筹码，含边池。
  - 非法动作兜底：能过牌就过牌，否则弃牌。
  - 奇数筹码给庄家左手第一个赢家。
  - 隐藏信息：observe 只给本座暗牌；对手可见的只有明牌，摊牌才亮全部 5 张。

牌用 0..51 整数：rank 2..14（A 高）、suit 0..3（s/h/d/c）。字符串形如 "As"、"Td"。
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

RANK_CHARS = "23456789TJQKA"
SUIT_CHARS = "shdc"

# 下注轮 0..3，4 = 摊牌
STREETS = (0, 1, 2, 3)
SHOWDOWN = 4
_STREET_NAMES = ("third", "fourth", "fifth", "sixth", "showdown")
# 牌数口径：每轮开牌后各自手上有几张（暗+明）
_STREET_CARDS = (2, 3, 4, 5)

_HAND_NAMES = (
    "high_card", "pair", "two_pair", "trips", "straight",
    "flush", "full_house", "quads", "straight_flush",
)

FOLD, CHECK, CALL = "FOLD", "CHECK", "CALL"
RAISE_TOKENS = ("min", "half", "pot", "allin")


def card_str(card: int) -> str:
    return RANK_CHARS[card // 4] + SUIT_CHARS[card % 4]


def parse_card(text: str) -> int:
    s = text.strip()
    rank = RANK_CHARS.index(s[0].upper())
    suit = SUIT_CHARS.index(s[1].lower())
    return rank * 4 + suit


def hand_name(category: int) -> str:
    return _HAND_NAMES[category]


# ---------------------------------------------------------------- 牌型评估

def _straight_high(ranks: list[int]) -> int | None:
    """五个不同点数里能否成顺，返回顺子最高张的 rank（A-5 视作 5 高）。"""
    uniq = sorted(set(ranks))
    if len(uniq) != 5:
        return None
    if uniq == [2, 3, 4, 5, 14]:
        return 5
    if uniq[-1] - uniq[0] == 4:
        return uniq[-1]
    return None


def eval5(cards: tuple[int, ...]) -> tuple[int, ...]:
    """五张牌 -> (类别, 比较用点数...) 元组，元组越大牌越好。"""
    ranks = sorted((c // 4 + 2 for c in cards), reverse=True)
    suits = [c % 4 for c in cards]
    flush = len(set(suits)) == 1
    counts: dict[int, int] = {}
    for r in ranks:
        counts[r] = counts.get(r, 0) + 1
    # 先按「张数多、点数大」排序，用于对子/葫芦/四条的比较
    shape = sorted(((n, r) for r, n in counts.items()), reverse=True)
    shape_nums = tuple(n for n, _ in shape)
    shape_ranks = tuple(r for _, r in shape)

    straight_high = _straight_high(ranks)
    if flush and straight_high:
        return (8, straight_high)
    if shape_nums[0] == 4:
        return (7,) + shape_ranks
    if shape_nums[:2] == (3, 2):
        return (6,) + shape_ranks
    if flush:
        return (5,) + tuple(ranks)
    if straight_high:
        return (4, straight_high)
    if shape_nums[0] == 3:
        return (3,) + shape_ranks
    if shape_nums[:2] == (2, 2):
        return (2,) + shape_ranks
    if shape_nums[0] == 2:
        return (1,) + shape_ranks
    return (0,) + tuple(ranks)


def eval_partial(cards: tuple[int, ...]) -> tuple[int, ...]:
    """不足 5 张时的粗评：只认到「四条 / 葫芦 / 三条 / 两对 / 一对 / 高牌」，不假装能认顺同花。"""
    if len(cards) >= 5:
        return eval5(tuple(cards[:5]))
    ranks = sorted((c // 4 + 2 for c in cards), reverse=True)
    counts: dict[int, int] = {}
    for r in ranks:
        counts[r] = counts.get(r, 0) + 1
    shape = sorted(((n, r) for r, n in counts.items()), reverse=True)
    nums = tuple(n for n, _ in shape)
    order = tuple(r for _, r in shape)
    if not nums:
        return (0,)
    if nums[0] == 4:
        return (7,) + order
    if nums[:2] == (3, 2):
        return (6,) + order
    if nums[0] == 3:
        return (3,) + order
    if nums[:2] == (2, 2):
        return (2,) + order
    if nums[0] == 2:
        return (1,) + order
    return (0,) + tuple(ranks)


# ---------------------------------------------------------------- 状态

@dataclass(frozen=True)
class ShowhandState:
    """不可变局面。牌面/筹码都是定长元组，step 返回新对象。"""

    tick: int
    hand_no: int
    max_hands: int
    max_ticks: int
    street: int                     # 0..3 下注轮，4 摊牌
    to_act: int
    hole: tuple[tuple[int, ...], ...]   # 每人暗牌 0..2 张（第 1 张、第 5 张）
    up: tuple[tuple[int, ...], ...]     # 每人明牌 0..3 张（第 2~4 张）
    deck: tuple[int, ...]
    deck_pos: int
    stacks: tuple[int, ...]
    bet: tuple[int, ...]            # 本街已投入
    total: tuple[int, ...]          # 本手已投入（含 ante）
    folded: tuple[bool, ...]
    allin: tuple[bool, ...]
    acted: tuple[bool, ...]
    current_bet: int
    min_raise: int
    dealer: int
    ante: int
    min_bet: int
    last: tuple                     # (seat, action, amount)
    last_result: tuple | None       # (winners, label, deltas, revealed)
    match_done: bool


class Showhand:
    """五张梭哈内核（2..3 座）。"""

    # --- 1) 开局 ---
    def init(self, seed: int, config: dict, seats: int) -> ShowhandState:
        if not 2 <= seats <= 3:
            raise ValueError(f"梭哈支持 2..3 座，收到 seats={seats}")
        cfg = {
            "starting_stack": int(config.get("starting_stack", 200)),
            "ante": int(config.get("ante", 1)),
            "min_bet": int(config.get("min_bet", 2)),
            "max_hands": int(config.get("max_hands", 12)),
            "max_ticks": int(config.get("max_ticks", 900)),
        }
        if cfg["ante"] < 0:
            raise ValueError("ante 不能为负")
        if cfg["min_bet"] <= 0:
            raise ValueError("min_bet 必须为正")
        if cfg["starting_stack"] < cfg["ante"] + cfg["min_bet"] * 2:
            raise ValueError("起始筹码至少够 ante + 2 个最小注")
        base = ShowhandState(
            tick=0, hand_no=0,
            max_hands=max(1, cfg["max_hands"]), max_ticks=max(1, cfg["max_ticks"]),
            street=0, to_act=0,
            hole=tuple(() for _ in range(seats)),
            up=tuple(() for _ in range(seats)),
            deck=(), deck_pos=0,
            stacks=tuple(cfg["starting_stack"] for _ in range(seats)),
            bet=tuple(0 for _ in range(seats)),
            total=tuple(0 for _ in range(seats)),
            folded=tuple(False for _ in range(seats)),
            allin=tuple(False for _ in range(seats)),
            acted=tuple(False for _ in range(seats)),
            current_bet=0, min_raise=cfg["min_bet"],
            dealer=seats - 1,           # 第一手由 _next_hand 轮成 0 号庄
            ante=cfg["ante"], min_bet=cfg["min_bet"],
            last=(), last_result=None, match_done=False,
        )
        return self._next_hand(base, seed, 0)

    # --- 2) 观察（只给本座暗牌 + 各家明牌） ---
    def observe(self, state: ShowhandState, seat: int) -> dict:
        n = len(state.stacks)
        # 摊牌帧（street=SHOWDOWN）是纯展示帧：人人都没得选，等一拍再开下一手
        your_turn = (not state.match_done) and state.to_act == seat and state.street < SHOWDOWN
        legal = self._legal(state, seat) if your_turn else ["STAY"]
        pot = sum(state.total)
        mine_hole = list(state.hole[seat]) if seat < n else []
        mine_up = list(state.up[seat]) if seat < n else []
        mine_all = tuple(sorted(mine_hole + mine_up))
        made = eval_partial(mine_all)

        # 摊牌帧才亮出参与摊牌者的全部 5 张
        revealed: dict[int, list[str]] = {}
        if state.last_result is not None and state.street == SHOWDOWN:
            for rseat, cards in state.last_result[3]:
                revealed[rseat] = [card_str(c) for c in cards]

        players = []
        for i in range(n):
            players.append({
                "seat": i,
                "stack": state.stacks[i],
                "bet": state.bet[i],
                "total": state.total[i],
                "folded": state.folded[i],
                "allin": state.allin[i],
                "up": [card_str(c) for c in state.up[i]],
                "score": state.stacks[i],
                "cards": revealed.get(i, []),
            })

        last_result = None
        if state.last_result is not None:
            winners, label, deltas, _revealed = state.last_result
            last_result = {
                "winners": list(winners),
                "label": label,
                "deltas": list(deltas),
                "revealed": {str(s): [card_str(c) for c in cs] for s, cs in _revealed},
            }

        return {
            "tick": state.tick,
            "you": {
                "seat": seat,
                "hole": [card_str(c) for c in mine_hole],
                "up": [card_str(c) for c in mine_up],
                "stack": state.stacks[seat],
                "bet": state.bet[seat],
                "total": state.total[seat],
                "to_call": max(0, state.current_bet - state.bet[seat]),
                "your_turn": your_turn,
                "made_hand": hand_name(made[0]),
            },
            "visible": {
                "hand_no": state.hand_no,
                "max_hands": state.max_hands,
                "street": state.street,
                "street_name": _STREET_NAMES[state.street],
                "cards_per_player": _STREET_CARDS[min(state.street, 3)],
                "pot": pot,
                "current_bet": state.current_bet,
                "min_raise": state.min_raise,
                "to_act": state.to_act,
                "dealer": state.dealer,
                "ante": state.ante,
                "min_bet": state.min_bet,
                "players": players,
                "last_result": last_result,
                "match_done": state.match_done,
                # 平台 state 帧的通用字段（牌桌不用，观战页要）
                "turn": state.to_act,
                "size": 0,
                "food": [],
            },
            "legal_actions": legal,
        }

    # --- 3) 推进一个动作 ---
    def step(self, state: ShowhandState, actions: list[dict]) -> ShowhandState:
        if state.match_done:
            return state
        if state.street == SHOWDOWN:
            # 上一手已结算并让人看了一拍摊牌帧，这里才真正开下一手
            return self._next_hand(state, self._seed_of(state), state.hand_no + 1)
        seat = state.to_act
        act = actions[seat] if seat < len(actions) else None
        name = act.get("action") if isinstance(act, dict) else None
        legal = self._legal(state, seat)
        if name not in legal:
            name = CHECK if CHECK in legal else FOLD
        return self._apply(state, seat, name)

    def _apply(self, state: ShowhandState, seat: int, name: str) -> ShowhandState:
        n = len(state.stacks)
        stacks = list(state.stacks)
        bet = list(state.bet)
        total = list(state.total)
        folded = list(state.folded)
        allin = list(state.allin)
        acted = list(state.acted)
        current_bet = state.current_bet
        min_raise = state.min_raise
        to_call = max(0, current_bet - bet[seat])
        amount = 0

        if name == FOLD:
            folded[seat] = True
            acted[seat] = True
        elif name == CHECK:
            acted[seat] = True
        elif name == CALL:
            pay = min(to_call, stacks[seat])
            stacks[seat] -= pay
            bet[seat] += pay
            total[seat] += pay
            amount = pay
            if stacks[seat] == 0:
                allin[seat] = True
            acted[seat] = True
        else:  # RAISE:xxx
            target = self._raise_amount(state, seat, name.split(":", 1)[1])
            pay = min(max(0, target - bet[seat]), stacks[seat])
            stacks[seat] -= pay
            bet[seat] += pay
            total[seat] += pay
            amount = bet[seat]
            if bet[seat] > current_bet:
                min_raise = max(state.min_bet, bet[seat] - current_bet)
                current_bet = bet[seat]
                acted = [False] * n
            acted[seat] = True
            if stacks[seat] == 0:
                allin[seat] = True

        nxt = ShowhandState(
            tick=state.tick + 1, hand_no=state.hand_no,
            max_hands=state.max_hands, max_ticks=state.max_ticks,
            street=state.street, to_act=seat,
            hole=state.hole, up=state.up, deck=state.deck, deck_pos=state.deck_pos,
            stacks=tuple(stacks), bet=tuple(bet), total=tuple(total),
            folded=tuple(folded), allin=tuple(allin), acted=tuple(acted),
            current_bet=current_bet, min_raise=min_raise,
            dealer=state.dealer, ante=state.ante, min_bet=state.min_bet,
            last=(seat, name, amount), last_result=state.last_result, match_done=False,
        )

        # 只剩一个人：这手结束
        alive = [i for i in range(n) if not folded[i]]
        if len(alive) == 1:
            return self._finish_hand(nxt, "fold", revealed=())

        if self._round_complete(nxt):
            live = [i for i in range(n) if not folded[i] and not allin[i]]
            if nxt.street >= 3 or len(live) <= 1:
                nxt = self._run_out(nxt)
                return self._finish_hand(nxt, "showdown", revealed=None)
            return self._next_street(nxt)

        nxt = self._set_to_act(nxt, (nxt.to_act + 1) % n)
        return nxt

    # --- 4) 结算 ---
    def result(self, state: ShowhandState) -> dict:
        scores = list(state.stacks)
        if len(scores) < 2:
            return {"scores": scores, "outcome": "draw"}
        best = max(scores)
        if scores[0] == best and scores.count(best) == 1:
            outcome = "win"
        elif scores[0] == best:
            outcome = "draw"
        else:
            outcome = "loss"
        return {"scores": scores, "outcome": outcome}

    # --- 5) 终局 ---
    def is_terminal(self, state: ShowhandState) -> bool:
        return state.match_done

    # --- 6) 指纹 ---
    def hash(self, state: ShowhandState) -> str:
        payload = (
            state.tick, state.hand_no, state.street, state.to_act, state.hole, state.up,
            state.deck, state.deck_pos, state.stacks, state.bet, state.total, state.folded,
            state.allin, state.acted, state.current_bet, state.min_raise, state.dealer,
            state.last, state.last_result, state.match_done,
        )
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # --- 发牌与手牌流程 ------------------------------------------------
    def _next_hand(self, state: ShowhandState, seed: int, hand_no: int) -> ShowhandState:
        """开新手：洗牌、收 ante、发「1 暗 + 1 明」、定先手。"""
        n = len(state.stacks)
        rng = random.Random((seed * 1_000_003) ^ (hand_no * 7919) ^ 0x5A0D)
        deck = list(range(52))
        rng.shuffle(deck)
        pos = 0

        dealer = (state.dealer + 1) % n
        stacks = list(state.stacks)
        total = [0] * n
        # ante 入池（筹码不足就全下 ante）
        for i in range(n):
            pay = min(state.ante, stacks[i])
            stacks[i] -= pay
            total[i] = pay
        allin = [stacks[i] == 0 for i in range(n)]

        hole: list[tuple[int, ...]] = [tuple() for _ in range(n)]
        up: list[tuple[int, ...]] = [tuple() for _ in range(n)]
        order = [(dealer + 1 + k) % n for k in range(n)]
        # 第一张暗牌
        for s in order:
            hole[s] = (deck[pos],)
            pos += 1
        # 第二张明牌
        for s in order:
            up[s] = (deck[pos],)
            pos += 1

        base = ShowhandState(
            tick=state.tick + 1, hand_no=hand_no,
            max_hands=state.max_hands, max_ticks=state.max_ticks,
            street=0, to_act=0,
            hole=tuple(hole), up=tuple(up),
            deck=tuple(deck), deck_pos=pos,
            stacks=tuple(stacks), bet=tuple(0 for _ in range(n)), total=tuple(total),
            folded=tuple(False for _ in range(n)),
            allin=tuple(allin),
            acted=tuple(False for _ in range(n)),
            current_bet=0, min_raise=state.min_bet,
            dealer=dealer, ante=state.ante, min_bet=state.min_bet,
            last=(dealer, "ANTE", state.ante), last_result=state.last_result,
            match_done=False,
        )
        return self._set_to_act(base, self._bring_in(base))

    def _deal_street_card(self, state: ShowhandState, dark: bool) -> ShowhandState:
        """给每个未弃牌者发一张（dark=True 进暗牌，否则进明牌）。"""
        n = len(state.stacks)
        deck = list(state.deck)
        pos = state.deck_pos
        hole = [tuple(x) for x in state.hole]
        up = [tuple(x) for x in state.up]
        order = [(state.dealer + 1 + k) % n for k in range(n)]
        for s in order:
            if state.folded[s]:
                continue
            if pos >= len(deck):
                # 牌不够（正常 3 人 5 张共 15 张，52 张绝对够；这里只是防御）
                deck.extend(range(52))
                pos = len(deck)
            card = deck[pos]
            pos += 1
            if dark:
                hole[s] = hole[s] + (card,)
            else:
                up[s] = up[s] + (card,)
        return ShowhandState(
            tick=state.tick, hand_no=state.hand_no,
            max_hands=state.max_hands, max_ticks=state.max_ticks,
            street=state.street, to_act=state.to_act,
            hole=tuple(hole), up=tuple(up), deck=tuple(deck), deck_pos=pos,
            stacks=state.stacks, bet=state.bet, total=state.total,
            folded=state.folded, allin=state.allin, acted=state.acted,
            current_bet=state.current_bet, min_raise=state.min_raise,
            dealer=state.dealer, ante=state.ante, min_bet=state.min_bet,
            last=state.last, last_result=state.last_result, match_done=state.match_done,
        )

    def _next_street(self, state: ShowhandState) -> ShowhandState:
        """进入下一街：发牌（第 3、4 张明牌，第 5 张暗牌）、清本街注、明牌最大者先说话。"""
        street = state.street + 1
        n = len(state.stacks)
        nxt = ShowhandState(
            tick=state.tick + 1, hand_no=state.hand_no,
            max_hands=state.max_hands, max_ticks=state.max_ticks,
            street=street, to_act=state.to_act,
            hole=state.hole, up=state.up, deck=state.deck, deck_pos=state.deck_pos,
            stacks=state.stacks, bet=tuple(0 for _ in range(n)),
            total=state.total, folded=state.folded, allin=state.allin,
            acted=tuple(False for _ in range(n)),
            current_bet=0, min_raise=state.min_bet,
            dealer=state.dealer, ante=state.ante, min_bet=state.min_bet,
            last=(state.to_act, "DEAL", street), last_result=state.last_result,
            match_done=False,
        )
        nxt = self._deal_street_card(nxt, dark=(street == 3))
        return self._set_to_act(nxt, self._bring_in(nxt))

    def _run_out(self, state: ShowhandState) -> ShowhandState:
        """没人能再下注了：把剩下的牌补完，直接进摊牌。"""
        nxt = state
        while nxt.street < 3:
            nxt = ShowhandState(
                tick=nxt.tick + 1, hand_no=nxt.hand_no,
                max_hands=nxt.max_hands, max_ticks=nxt.max_ticks,
                street=nxt.street + 1, to_act=nxt.to_act,
                hole=nxt.hole, up=nxt.up, deck=nxt.deck, deck_pos=nxt.deck_pos,
                stacks=nxt.stacks, bet=nxt.bet, total=nxt.total,
                folded=nxt.folded, allin=nxt.allin, acted=nxt.acted,
                current_bet=nxt.current_bet, min_raise=nxt.min_raise,
                dealer=nxt.dealer, ante=nxt.ante, min_bet=nxt.min_bet,
                last=nxt.last, last_result=nxt.last_result, match_done=nxt.match_done,
            )
            nxt = self._deal_street_card(nxt, dark=(nxt.street == 3))
        return ShowhandState(
            tick=nxt.tick + 1, hand_no=nxt.hand_no,
            max_hands=nxt.max_hands, max_ticks=nxt.max_ticks,
            street=SHOWDOWN, to_act=nxt.to_act,
            hole=nxt.hole, up=nxt.up, deck=nxt.deck, deck_pos=nxt.deck_pos,
            stacks=nxt.stacks, bet=nxt.bet, total=nxt.total,
            folded=nxt.folded, allin=nxt.allin, acted=nxt.acted,
            current_bet=nxt.current_bet, min_raise=nxt.min_raise,
            dealer=nxt.dealer, ante=nxt.ante, min_bet=nxt.min_bet,
            last=nxt.last, last_result=nxt.last_result, match_done=nxt.match_done,
        )

    def _finish_hand(self, state: ShowhandState, how: str, revealed) -> ShowhandState:
        """结算这一手：分池（含边池）-> 记结果 -> 决定开下一手还是收局。"""
        n = len(state.stacks)
        stacks = list(state.stacks)

        scored: list[tuple[int, tuple[int, ...]]] = []
        for i in range(n):
            if state.folded[i]:
                continue
            cards = tuple(state.hole[i] + state.up[i])
            scored.append((i, eval_partial(cards)))
        if not scored:
            scored = [(i, (0,)) for i in range(n)]

        reveal: list[tuple[int, tuple[int, ...]]] = []
        if how == "showdown":
            for seat, _ in scored:
                reveal.append((seat, tuple(state.hole[seat] + state.up[seat])))

        pot = sum(state.total)
        best_label = "fold"
        winners_all: list[int] = []

        # 边池分层：按各家本手投入的档位切
        levels = sorted({t for t in state.total if t > 0})
        prev = 0
        for lv in levels:
            layer = sum(max(0, min(t, lv) - prev) for t in state.total)
            prev = lv
            if layer <= 0:
                continue
            eligible = [(seat, val) for seat, val in scored if state.total[seat] >= lv]
            if not eligible:
                continue
            best = max(val for _, val in eligible)
            winners = [seat for seat, val in eligible if val == best]
            share, rem = divmod(layer, len(winners))
            for w in winners:
                stacks[w] += share
                if w not in winners_all:
                    winners_all.append(w)
            # 奇数筹码给庄家左手第一个赢家
            ordered = sorted(winners, key=lambda s: (s - state.dealer - 1) % n)
            for k in range(rem):
                stacks[ordered[k % len(ordered)]] += 1
            if how == "showdown":
                best_label = hand_name(best[0])

        deltas = tuple(stacks[i] - state.stacks[i] for i in range(n))
        last_result = (tuple(winners_all), best_label, deltas, tuple(reveal))

        busted = any(s <= 0 for s in stacks)
        done = busted or (state.hand_no + 1 >= state.max_hands) or state.tick >= state.max_ticks

        nxt = ShowhandState(
            tick=state.tick + 1, hand_no=state.hand_no,
            max_hands=state.max_hands, max_ticks=state.max_ticks,
            street=SHOWDOWN, to_act=state.to_act,
            hole=state.hole, up=state.up, deck=state.deck, deck_pos=state.deck_pos,
            stacks=tuple(stacks),
            bet=tuple(0 for _ in range(n)), total=tuple(0 for _ in range(n)),
            folded=state.folded, allin=state.allin, acted=state.acted,
            current_bet=state.current_bet, min_raise=state.min_raise,
            dealer=state.dealer, ante=state.ante, min_bet=state.min_bet,
            last=(state.to_act, "HAND_END", pot), last_result=last_result,
            match_done=done,
        )
        if done:
            return nxt
        # 不在这里直接开下一手：把 street=SHOWDOWN 的结算帧留给外面观测一拍（观战/回放要亮牌）
        return nxt

    def _seed_of(self, state: ShowhandState) -> int:
        """从牌堆指纹回推 seed（保证下一手洗牌仍可复现）。"""
        h = hashlib.sha256(repr(state.deck).encode()).hexdigest()
        return int(h[:8], 16)

    # --- 先手与辅助 ----------------------------------------------------
    def _bring_in(self, state: ShowhandState) -> int:
        """明牌最大者先说话；同点同花色按庄家左手顺位取第一个。"""
        n = len(state.stacks)
        order = [(state.dealer + 1 + k) % n for k in range(n)]
        best_seat = -1
        best_key = (-1, -1)
        for s in order:
            if state.folded[s] or state.allin[s]:
                continue
            cards = state.up[s]
            if not cards:
                key = (0, -1)
            else:
                # 花色强度：黑桃(0) 最大 -> 3 - suit
                top = max(cards, key=lambda c: (c // 4, 3 - (c % 4)))
                key = (top // 4, 3 - (top % 4))
            if key > best_key:
                best_key = key
                best_seat = s
        if best_seat >= 0:
            return best_seat
        # 全都在 allin / 弃牌：保持原位
        return state.to_act % n

    def _round_complete(self, state: ShowhandState) -> bool:
        n = len(state.stacks)
        live = [i for i in range(n) if not state.folded[i] and not state.allin[i]]
        if not live:
            return True
        return all(state.bet[i] == state.current_bet and state.acted[i] for i in live)

    def _set_to_act_index(self, state: ShowhandState, begin: int) -> int:
        n = len(state.stacks)
        for k in range(n):
            seat = (begin + k) % n
            if not state.folded[seat] and not state.allin[seat]:
                return seat
        return begin % n

    def _set_to_act(self, state: ShowhandState, begin: int) -> ShowhandState:
        seat = self._set_to_act_index(state, begin)
        return ShowhandState(
            tick=state.tick, hand_no=state.hand_no,
            max_hands=state.max_hands, max_ticks=state.max_ticks,
            street=state.street, to_act=seat,
            hole=state.hole, up=state.up, deck=state.deck, deck_pos=state.deck_pos,
            stacks=state.stacks, bet=state.bet, total=state.total,
            folded=state.folded, allin=state.allin, acted=state.acted,
            current_bet=state.current_bet, min_raise=state.min_raise,
            dealer=state.dealer, ante=state.ante, min_bet=state.min_bet,
            last=state.last, last_result=state.last_result, match_done=state.match_done,
        )

    def _raise_amount(self, state: ShowhandState, seat: int, token: str) -> int:
        token = (token or "").strip().lower()
        max_to = state.bet[seat] + state.stacks[seat]
        pot = sum(state.total)
        need = state.current_bet - state.bet[seat]
        if token == "min":
            return state.current_bet + state.min_raise
        if token == "half":
            target = state.bet[seat] + need + int(pot * 0.5)
            return max(target, state.current_bet + state.min_raise)
        if token == "pot":
            return state.bet[seat] + need + pot
        return max_to  # allin

    def _legal(self, state: ShowhandState, seat: int) -> list[str]:
        if state.match_done:
            return ["STAY"]
        n = len(state.stacks)
        if seat >= n or state.folded[seat] or state.allin[seat]:
            return ["STAY"]
        to_call = max(0, state.current_bet - state.bet[seat])
        out: list[str] = []
        if to_call > 0:
            out.append(FOLD)
            out.append(CALL)
        else:
            out.append(CHECK)
        max_to = state.bet[seat] + state.stacks[seat]
        seen: set[int] = set()
        for token in RAISE_TOKENS:
            amount = self._raise_amount(state, seat, token)
            amount = min(amount, max_to)
            if amount <= state.current_bet:
                continue
            if token != "allin" and amount < state.current_bet + state.min_raise:
                continue
            if amount in seen:
                continue
            seen.add(amount)
            out.append(f"RAISE:{token}")
        return out
