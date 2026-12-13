"""五子棋（Gomoku，自由规则连珠）：15x15、完全信息、回合制、先手黑棋。

平台薄内核六方法实现（duck-typed，不 import 平台层，纯标准库）：
  init / observe / step / result / is_terminal / hash

规则取舍（对应游戏清单里「★ 难度、最干净的对抗闭环」）：
  - 自由规则：横竖斜任意方向连成 5 子及以上即胜，黑棋无禁手（不做双三/双四/长连禁手）。
  - seat0 = 黑棋先手，seat1 = 白棋；一 tick 一手，tick 即已落子数。
  - 棋盘下满且无人五连判和。
  - 当前手动作非法（越界、格式错、已占、STAY）由引擎兜底判负：对手直接获胜。
    非当前手座位的 legal_actions 恒为 ["STAY"]，其动作被忽略，不参与判负。
  - 无随机量：同 seed / 同手顺必然逐拍一致。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

EMPTY = -1
BLACK = 0
WHITE = 1
DRAW = -1

_MARKS = {EMPTY: ".", BLACK: "B", WHITE: "W"}
_DIRS = ((1, 0), (0, 1), (1, 1), (1, -1))


@dataclass(frozen=True)
class GomokuState:
    """不可变局面。cells 按行优先扁平存，-1 空 / 0 黑 / 1 白。"""

    size: int
    tick: int
    max_ticks: int
    turn: int
    cells: tuple[int, ...]
    last_move: tuple[int, int] | None
    winner: int | None  # None=未终局；-1=和棋；0/1=该座获胜
    win_line: tuple[tuple[int, int], ...]
    forfeit: int | None  # 因非法动作被判负的座位


def format_action(x: int, y: int) -> str:
    """(x, y) -> 代数坐标，列 A..O 从左到右，行 1..15 从上到下。"""
    return f"{chr(ord('A') + x)}{y + 1}"


def parse_action(name: object, size: int) -> tuple[int, int] | None:
    """代数坐标 -> (x, y)；非法返回 None。"""
    if not isinstance(name, str):
        return None
    s = name.strip().upper()
    if len(s) < 2:
        return None
    col, row = s[0], s[1:]
    if not ("A" <= col <= "Z") or not row.isdigit():
        return None
    x = ord(col) - ord("A")
    y = int(row) - 1
    if 0 <= x < size and 0 <= y < size:
        return x, y
    return None


class Gomoku:
    """自由规则五子棋内核。"""

    # --- 1) 开局 ---
    def init(self, seed: int, config: dict, seats: int) -> GomokuState:
        if seats != 2:
            raise ValueError(f"五子棋仅支持 2 座，收到 seats={seats}")
        size = int(config.get("size", 15))
        if not 5 <= size <= 26:
            raise ValueError(f"size 需在 5..26，收到 {size}")
        max_ticks = int(config.get("max_ticks", size * size))
        max_ticks = max(1, min(max_ticks, size * size))
        return GomokuState(
            size=size,
            tick=0,
            max_ticks=max_ticks,
            turn=BLACK,
            cells=(EMPTY,) * (size * size),
            last_move=None,
            winner=None,
            win_line=(),
            forfeit=None,
        )

    # --- 2) 观察（完全信息，按座位标出轮次） ---
    def observe(self, state: GomokuState, seat: int) -> dict:
        size = state.size
        rows = [
            "".join(_MARKS[c] for c in state.cells[y * size : (y + 1) * size])
            for y in range(size)
        ]
        your_turn = state.winner is None and seat == state.turn
        legal = self._legal_actions(state) if your_turn else ["STAY"]
        stones = [0, 0]
        for c in state.cells:
            if c != EMPTY:
                stones[c] += 1
        return {
            "tick": state.tick,
            "you": {
                "seat": seat,
                "mark": "B" if seat == BLACK else "W",
                "your_turn": your_turn,
                "stones": stones[seat],
            },
            "visible": {
                "size": size,
                "board": rows,
                "turn": state.turn,
                "last_move": list(state.last_move) if state.last_move else None,
                "winner": state.winner,
                "win_line": [list(p) for p in state.win_line],
                "forfeit": state.forfeit,
                "players": [
                    {"seat": BLACK, "mark": "B", "stones": stones[BLACK], "score": stones[BLACK]},
                    {"seat": WHITE, "mark": "W", "stones": stones[WHITE], "score": stones[WHITE]},
                ],
                "food": [],
            },
            "legal_actions": legal,
        }

    # --- 3) 推进一手 ---
    def step(self, state: GomokuState, actions: list[dict]) -> GomokuState:
        if state.winner is not None:
            return state
        seat = state.turn
        act = actions[seat] if seat < len(actions) else None
        name = act.get("action") if isinstance(act, dict) else None
        pos = parse_action(name, state.size)

        tick = state.tick + 1
        if pos is None or state.cells[pos[1] * state.size + pos[0]] != EMPTY:
            # 非法动作：当前手判负，对手直接获胜（不推进棋盘）
            return GomokuState(
                size=state.size,
                tick=tick,
                max_ticks=state.max_ticks,
                turn=state.turn,
                cells=state.cells,
                last_move=state.last_move,
                winner=1 - seat,
                win_line=(),
                forfeit=seat,
            )

        x, y = pos
        cells = list(state.cells)
        cells[y * state.size + x] = seat
        cells_t = tuple(cells)

        line = self._five_at(cells_t, state.size, x, y, seat)
        if line:
            winner, win_line = seat, tuple(line)
        elif all(c != EMPTY for c in cells_t):
            winner, win_line = DRAW, ()
        elif tick >= state.max_ticks:
            winner, win_line = DRAW, ()
        else:
            winner, win_line = None, ()

        return GomokuState(
            size=state.size,
            tick=tick,
            max_ticks=state.max_ticks,
            turn=state.turn if winner is not None else 1 - seat,
            cells=cells_t,
            last_move=(x, y),
            winner=winner,
            win_line=win_line,
            forfeit=None,
        )

    # --- 4) 结算（scores 让平台按比分判胜负；outcome 给 seat0 视角） ---
    def result(self, state: GomokuState) -> dict:
        if state.winner == BLACK:
            return {"scores": [1, 0], "outcome": "win"}
        if state.winner == WHITE:
            return {"scores": [0, 1], "outcome": "loss"}
        return {"scores": [0, 0], "outcome": "draw"}

    # --- 5) 终局 ---
    def is_terminal(self, state: GomokuState) -> bool:
        return state.winner is not None

    # --- 6) 指纹（覆盖全部影响局面的字段） ---
    def hash(self, state: GomokuState) -> str:
        payload = (
            state.size,
            state.tick,
            state.max_ticks,
            state.turn,
            state.cells,
            state.last_move,
            state.winner,
            state.win_line,
            state.forfeit,
        )
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # --- helpers ---
    def _legal_actions(self, state: GomokuState) -> list[str]:
        size = state.size
        out = []
        for y in range(size):
            base = y * size
            for x in range(size):
                if state.cells[base + x] == EMPTY:
                    out.append(format_action(x, y))
        return out

    def _five_at(
        self, cells: tuple[int, ...], size: int, x: int, y: int, seat: int
    ) -> list[tuple[int, int]] | None:
        for dx, dy in _DIRS:
            run = [(x, y)]
            for sign in (1, -1):
                nx, ny = x + sign * dx, y + sign * dy
                while 0 <= nx < size and 0 <= ny < size and cells[ny * size + nx] == seat:
                    run.append((nx, ny))
                    nx += sign * dx
                    ny += sign * dy
            if len(run) >= 5:
                run.sort(key=lambda p: (p[1], p[0]))
                return run
        return None
