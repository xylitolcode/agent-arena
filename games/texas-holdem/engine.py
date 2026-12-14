"""德州扑克（Texas Hold'em，无限注，单挑为主）：隐藏信息、分街下注、摊牌比牌。

平台薄内核六方法实现（duck-typed，不 import 平台层，纯标准库）：
  init / observe / step / result / is_terminal / hash

规则取舍（对应清单里「隐藏信息 + 部分可观察 + 底池赔率」）：
  - 一局多手牌，打到有人筹码清零或满 max_hands 手；结算按最终筹码。
  - 盲注 SB/BB 固定（默认 1/2），起始筹码 200（100BB），无限注。
  - 单挑：庄家位下小盲、翻前先动；翻后非庄家先动。多人（2..6）按标准顺序。
  - 动作是固定词表，下注不传筹码数，只挑档位：FOLD / CHECK / CALL /
    RAISE:min / RAISE:half / RAISE:pot / RAISE:allin，具体金额由引擎算，
    这样动作空间有限、可复现、Agent 好写。
  - 非法动作兜底：能过牌就过牌，否则弃牌（判负整个比赛对扑克太重，牌局里弃一手更合理）。
  - 奇数筹码给庄家左手第一个赢家。
  - 隐藏信息：observe 只给本座的底牌；摊牌才把参与摊牌者的底牌放进上把结果。

牌用 0..51 整数：rank 2..14（A 高）、suit 0..3（s/h/d/c）。字符串形如 "As"、"Td"。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

RANK_CHARS = "23456789TJQKA"
SUIT_CHARS = "shdc"

PREFLOP, FLOP, TURN, RIVER, SHOWDOWN = 0, 1, 2, 3, 4
_STREET_NAMES = ("preflop", "flop", "turn", "river", "showdown")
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


def eval_best(cards: tuple[int, ...]) -> tuple[int, ...]:
    """2..7 张牌里挑最好的五张。少于 5 张时按已有牌粗评（翻前只看底牌）。"""
    n = len(cards)
    if n < 5:
        ranks = sorted((c // 4 + 2 for c in cards), reverse=True)
        return (0,) + tuple(ranks)
    if n == 5:
        return eval5(tuple(cards))
    best = None
    from itertools import combinations
    for combo in combinations(cards, 5):
        val = eval5(combo)
        if best is None or val > best:
            best = val
    return best or (0,)


@dataclass(frozen=True)
class PokerState:
    """不可变局面。所有筹码/牌面字段都是定长元组，step 返回新对象。"""

    tick: int
    hand_no: int
    max_hands: int
    max_ticks: int
    street: int
    to_act: int
    hole: tuple[tuple[int, int], ...]
    board: tuple[int, ...]
    deck: tuple[int, ...]
    deck_pos: int
    stacks: tuple[int, ...]
    bet: tuple[int, ...]          # 本街已投入
    total: tuple[int, ...]        # 本手已投入（含盲注）
    folded: tuple[bool, ...]
    allin: tuple[bool, ...]
    acted: tuple[bool, ...]
    current_bet: int
    min_raise: int
    button: int
    sb: int
    bb: int
    last: tuple                   # (seat, action_name, amount)
    last_result: tuple | None     # (winners, label, deltas, revealed, board_at_end)
    match_done: bool


class TexasHoldem:
    """无限注德州扑克内核（单挑为主，支持 2..6 座）。"""

    # --- 1) 开局 ---
    def init(self, seed: int, config: dict, seats: int) -> PokerState:
        if not 2 <= seats <= 6:
            raise ValueError(f"德州扑克支持 2..6 座，收到 seats={seats}")
        self_cfg = {
            "starting_stack": int(config.get("starting_stack", 200)),
            "sb": int(config.get("sb", 1)),
            "bb": int(config.get("bb", 2)),
            "max_hands": int(config.get("max_hands", 12)),
            "max_ticks": int(config.get("max_ticks", 800)),
        }
        if self_cfg["bb"] <= 0 or self_cfg["sb"] <= 0:
            raise ValueError("盲注必须为正")
        if self_cfg["starting_stack"] < self_cfg["bb"] * 2:
            raise ValueError("起始筹码至少要 2BB")
        base = PokerState(
            tick=0, hand_no=0, max_hands=max(1, self_cfg["max_hands"]),
            max_ticks=max(1, self_cfg["max_ticks"]),
            street=PREFLOP, to_act=0,
            hole=tuple((0, 0) for _ in range(seats)),
            board=(), deck=(), deck_pos=0,
            stacks=tuple(self_cfg["starting_stack"] for _ in range(seats)),
            bet=tuple(0 for _ in range(seats)),
            total=tuple(0 for _ in range(seats)),
            folded=tuple(False for _ in range(seats)),
            allin=tuple(False for _ in range(seats)),
            acted=tuple(False for _ in range(seats)),
            current_bet=0, min_raise=self_cfg["bb"],
            button=seats - 1,   # 第一手由 _next_hand 轮转成 0 号庄
            sb=self_cfg["sb"], bb=self_cfg["bb"],
            last=(), last_result=None, match_done=False,
        )
        return self._next_hand(base, seed, 0)

    # --- 2) 观察（只给本座底牌） ---
    def observe(self, state: PokerState, seat: int) -> dict:
        n = len(state.stacks)
        your_turn = (not state.match_done) and state.to_act == seat
        legal = self._legal(state, seat) if your_turn else ["STAY"]
        pot = sum(state.total)
        hole = list(state.hole[seat]) if seat < n else []
        made = eval_best(tuple(hole) + tuple(state.board))
        # 只有摊牌街才翻底牌：新手开局沿用上一手 last_result 时不能把旧底牌带出来
        revealed = {}
        if state.last_result is not None and state.street == SHOWDOWN:
            for rseat, c1, c2 in state.last_result[3]:
                revealed[rseat] = [card_str(c1), card_str(c2)]
        players = []
        for i in range(n):
            row = {
                "seat": i,
                "stack": state.stacks[i],
                "bet": state.bet[i],
                "total": state.total[i],
                "folded": state.folded[i],
                "allin": state.allin[i],
                "score": state.stacks[i],
                "cards": revealed.get(i, []),
            }
            players.append(row)
        last_result = None
        if state.last_result is not None:
            winners, label, deltas, _revealed, board_end = state.last_result
            last_result = {
                "winners": list(winners),
                "label": label,
                "deltas": list(deltas),
                "board": [card_str(c) for c in board_end],
            }
        return {
            "tick": state.tick,
            "you": {
                "seat": seat,
                "hole": [card_str(c) for c in hole],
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
                "board": [card_str(c) for c in state.board],
                "pot": pot,
                "current_bet": state.current_bet,
                "min_raise": state.min_raise,
                "to_act": state.to_act,
                "button": state.button,
                "sb": state.sb,
                "bb": state.bb,
                "players": players,
                "last_result": last_result,
                "match_done": state.match_done,
                # 兼容前端 state 帧的通用字段（牌桌不用，但观战页要）
                "turn": state.to_act,
                "size": 0,
                "food": [],
            },
            "legal_actions": legal,
        }

    # --- 3) 推进一手（一个动作） ---
    def step(self, state: PokerState, actions: list[dict]) -> PokerState:
        if state.match_done:
            return state
        seat = state.to_act
        act = actions[seat] if seat < len(actions) else None
        name = act.get("action") if isinstance(act, dict) else None
        legal = self._legal(state, seat)
        if name not in legal:
            # 兜底：能过牌就过牌，否则弃牌
            name = CHECK if CHECK in legal else FOLD
        return self._apply(state, seat, name)

    def _apply(self, state: PokerState, seat: int, name: str) -> PokerState:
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
                min_raise = max(state.bb, bet[seat] - current_bet)
                current_bet = bet[seat]
                acted = [False] * n
            acted[seat] = True
            if stacks[seat] == 0:
                allin[seat] = True

        nxt = PokerState(
            tick=state.tick + 1, hand_no=state.hand_no, max_hands=state.max_hands,
            max_ticks=state.max_ticks, street=state.street, to_act=seat,
            hole=state.hole, board=state.board, deck=state.deck, deck_pos=state.deck_pos,
            stacks=tuple(stacks), bet=tuple(bet), total=tuple(total),
            folded=tuple(folded), allin=tuple(allin), acted=tuple(acted),
            current_bet=current_bet, min_raise=min_raise, button=state.button,
            sb=state.sb, bb=state.bb,
            last=(seat, name, amount), last_result=state.last_result, match_done=False,
        )

        # 只剩一个人：这手结束
        alive = [i for i in range(n) if not folded[i]]
        if len(alive) == 1:
            return self._finish_hand(nxt, alive, "fold", revealed=())

        if self._round_complete(nxt):
            live = [i for i in range(n) if not folded[i] and not allin[i]]
            if nxt.street >= RIVER or len(live) <= 1:
                nxt = self._run_out_and_showdown(nxt)
                return self._finish_hand(nxt, None, "showdown", revealed=None)
            return self._next_street(nxt)

        nxt = self._set_to_act(nxt, (nxt.to_act + 1) % n)
        return nxt

    # --- 4) 结算 ---
    def result(self, state: PokerState) -> dict:
        scores = list(state.stacks)
        if len(scores) < 2:
            return {"scores": scores, "outcome": "draw"}
        if scores[0] > scores[1]:
            outcome = "win"
        elif scores[0] < scores[1]:
            outcome = "loss"
        else:
            outcome = "draw"
        return {"scores": scores, "outcome": outcome}

    # --- 5) 终局 ---
    def is_terminal(self, state: PokerState) -> bool:
        return state.match_done

    # --- 6) 指纹 ---
    def hash(self, state: PokerState) -> str:
        payload = (
            state.tick, state.hand_no, state.street, state.to_act, state.hole, state.board,
            state.deck, state.deck_pos, state.stacks, state.bet, state.total, state.folded,
            state.allin, state.acted, state.current_bet, state.min_raise, state.button,
            state.last, state.last_result, state.match_done,
        )
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # --- 发牌与手牌流程 ------------------------------------------------
    def _next_hand(self, state: PokerState, seed: int, hand_no: int) -> PokerState:
        """开新手：洗牌、发底牌、收盲注、定先手。"""
        n = len(state.stacks)
        import random
        rng = random.Random((seed * 1_000_003) ^ (hand_no * 7919) ^ 0x5EED)
        deck = list(range(52))
        rng.shuffle(deck)
        pos = 0
        hole = []
        for _ in range(n):
            hole.append((deck[pos], deck[pos + 1]))
            pos += 2
        board: tuple[int, ...] = ()
        button = (state.button + 1) % n

        stacks = list(state.stacks)
        bet = [0] * n
        total = [0] * n
        allin = [False] * n

        if n == 2:
            sb_seat, bb_seat = button, (button + 1) % n
        else:
            sb_seat, bb_seat = (button + 1) % n, (button + 2) % n

        def post(seat: int, amount: int) -> None:
            pay = min(amount, stacks[seat])
            stacks[seat] -= pay
            bet[seat] += pay
            total[seat] += pay
            if stacks[seat] == 0:
                allin[seat] = True

        post(sb_seat, state.sb)
        post(bb_seat, state.bb)
        current_bet = max(bet)
        first = (bb_seat + 1) % n

        fresh = PokerState(
            tick=state.tick, hand_no=hand_no, max_hands=state.max_hands,
            max_ticks=state.max_ticks, street=PREFLOP, to_act=first,
            hole=tuple(hole), board=board, deck=tuple(deck), deck_pos=pos,
            stacks=tuple(stacks), bet=tuple(bet), total=tuple(total),
            folded=tuple(False for _ in range(n)), allin=tuple(allin),
            acted=tuple(False for _ in range(n)),
            current_bet=current_bet, min_raise=state.bb, button=button,
            sb=state.sb, bb=state.bb, last=(sb_seat, "POST_SB", sb_seat),
            last_result=state.last_result, match_done=False,
        )
        live = [i for i in range(n) if not fresh.allin[i]]
        if len(live) <= 1 or self._round_complete(fresh):
            fresh = self._run_out_and_showdown(fresh)
            return self._finish_hand(fresh, None, "showdown", revealed=None)
        return self._set_to_act(fresh, first)

    def _next_street(self, state: PokerState) -> PokerState:
        n = len(state.stacks)
        street = state.street + 1
        deck = list(state.deck)
        pos = state.deck_pos
        board = list(state.board)
        need = 3 if street == FLOP else 1
        for _ in range(need):
            board.append(deck[pos])
            pos += 1
        first = self._set_to_act_index(state, (state.button + 1) % n)
        nxt = PokerState(
            tick=state.tick, hand_no=state.hand_no, max_hands=state.max_hands,
            max_ticks=state.max_ticks, street=street, to_act=first,
            hole=state.hole, board=tuple(board), deck=state.deck, deck_pos=pos,
            stacks=state.stacks, bet=tuple(0 for _ in range(n)),
            total=state.total, folded=state.folded, allin=state.allin,
            acted=tuple(False for _ in range(n)), current_bet=0, min_raise=state.bb,
            button=state.button, sb=state.sb, bb=state.bb,
            last=(state.to_act, _STREET_NAMES[street], 0),
            last_result=state.last_result, match_done=False,
        )
        return nxt

    def _run_out_and_showdown(self, state: PokerState) -> PokerState:
        """全下后把剩余公共牌一次发完（不再下注）。"""
        deck = list(state.deck)
        pos = state.deck_pos
        board = list(state.board)
        while len(board) < 5:
            board.append(deck[pos])
            pos += 1
        return PokerState(
            tick=state.tick, hand_no=state.hand_no, max_hands=state.max_hands,
            max_ticks=state.max_ticks, street=SHOWDOWN, to_act=state.to_act,
            hole=state.hole, board=tuple(board), deck=state.deck, deck_pos=pos,
            stacks=state.stacks, bet=state.bet, total=state.total, folded=state.folded,
            allin=state.allin, acted=state.acted, current_bet=state.current_bet,
            min_raise=state.min_raise, button=state.button, sb=state.sb, bb=state.bb,
            last=state.last, last_result=state.last_result, match_done=False,
        )

    def _finish_hand(self, state: PokerState, alive: list[int] | None,
                     how: str, revealed) -> PokerState:
        """结算这一手：分池 -> 记结果 -> 决定是开下一手还是收局。"""
        n = len(state.stacks)
        stacks = list(state.stacks)
        board = state.board

        scores = []
        for i in range(n):
            if not state.folded[i]:
                scores.append((i, eval_best(tuple(state.hole[i]) + tuple(board))))
        if not scores:
            scores = [(i, (0,)) for i in range(n)]

        order = [(state.button + 1 + k) % n for k in range(n)]
        reveal = []
        if how == "showdown":
            for seat, _ in scores:
                reveal.append((seat, state.hole[seat][0], state.hole[seat][1]))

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
            eligible = [(seat, val) for seat, val in scores if state.total[seat] >= lv]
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
            ordered = sorted(winners, key=lambda s: (s - state.button - 1) % n)
            for k in range(rem):
                stacks[ordered[k % len(ordered)]] += 1
            if how == "showdown":
                # 高牌（估值 0）也是真牌型，别把摊牌赢家标成 fold
                best_label = hand_name(best[0])

        deltas = tuple(stacks[i] - state.stacks[i] for i in range(n))
        last_result = (
            tuple(winners_all), best_label, deltas, tuple(reveal), tuple(board),
        )

        busted = any(s <= 0 for s in stacks)
        done = busted or (state.hand_no + 1 >= state.max_hands) or state.tick >= state.max_ticks

        nxt = PokerState(
            tick=state.tick, hand_no=state.hand_no, max_hands=state.max_hands,
            max_ticks=state.max_ticks, street=SHOWDOWN, to_act=state.to_act,
            hole=state.hole, board=board, deck=state.deck, deck_pos=state.deck_pos,
            # 池子已结算：本街/本手投入清零，筹码全在 stacks 里（守恒口径）
            stacks=tuple(stacks), bet=tuple(0 for _ in range(n)),
            total=tuple(0 for _ in range(n)), folded=state.folded,
            allin=state.allin, acted=state.acted, current_bet=state.current_bet,
            min_raise=state.min_raise, button=state.button, sb=state.sb, bb=state.bb,
            last=(state.to_act, "HAND_END", pot), last_result=last_result,
            match_done=done,
        )
        if done:
            return nxt
        return self._next_hand(nxt, self._seed_of(state), state.hand_no + 1)

    def _seed_of(self, state: PokerState) -> int:
        """从牌堆指纹回推 seed（保证下一手洗牌仍可复现）。"""
        h = hashlib.sha256(repr(state.deck).encode()).hexdigest()
        return int(h[:8], 16)

    # --- 辅助 ---------------------------------------------------------
    def _round_complete(self, state: PokerState) -> bool:
        n = len(state.stacks)
        live = [i for i in range(n) if not state.folded[i] and not state.allin[i]]
        if not live:
            return True
        return all(state.bet[i] == state.current_bet and state.acted[i] for i in live)

    def _set_to_act_index(self, state: PokerState, begin: int) -> int:
        n = len(state.stacks)
        for k in range(n):
            seat = (begin + k) % n
            if not state.folded[seat] and not state.allin[seat]:
                return seat
        return begin % n

    def _set_to_act(self, state: PokerState, begin: int) -> PokerState:
        seat = self._set_to_act_index(state, begin)
        return PokerState(
            tick=state.tick, hand_no=state.hand_no, max_hands=state.max_hands,
            max_ticks=state.max_ticks, street=state.street, to_act=seat,
            hole=state.hole, board=state.board, deck=state.deck, deck_pos=state.deck_pos,
            stacks=state.stacks, bet=state.bet, total=state.total, folded=state.folded,
            allin=state.allin, acted=state.acted, current_bet=state.current_bet,
            min_raise=state.min_raise, button=state.button, sb=state.sb, bb=state.bb,
            last=state.last, last_result=state.last_result, match_done=state.match_done,
        )

    def _raise_amount(self, state: PokerState, seat: int, token: str) -> int:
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

    def _legal(self, state: PokerState, seat: int) -> list[str]:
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
