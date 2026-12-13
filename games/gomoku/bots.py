"""五子棋内置基线 bot：random / greedy / minimax 三档。

契约：handler(obs: dict, rng: Random) -> {"action": "<代数坐标>"}
  - obs 来自内核 observe；非当前手 legal_actions 只有 "STAY"，原样返回即可。
  - 随机性只用入参 rng，保持同 seed 可复现。
  - 每个动作必须落在 legal_actions 内；否则内核判负。

三档强度（对应清单里的「随机 + 贪心 + 一层极小极大」）：
  - tier0_random：合法手随机。
  - tier1_greedy：先赢、再堵、再按四方向棋型分挑点。
  - tier2_minimax：先赢/堵之后，对我方候选点做一层对手最佳应手（2-ply）估值。
"""
from __future__ import annotations

EMPTY = -1
BLACK = 0
WHITE = 1
_DIRS = ((1, 0), (0, 1), (1, 1), (1, -1))
_WIN = 10_000_000


def _parse(name: object, size: int) -> tuple[int, int] | None:
    if not isinstance(name, str):
        return None
    s = name.strip().upper()
    if len(s) < 2:
        return None
    col, row = s[0], s[1:]
    if not ("A" <= col <= "Z") or not row.isdigit():
        return None
    x, y = ord(col) - ord("A"), int(row) - 1
    if 0 <= x < size and 0 <= y < size:
        return x, y
    return None


def _fmt(x: int, y: int) -> str:
    return f"{chr(ord('A') + x)}{y + 1}"


def _board(obs: dict) -> tuple[list[int], int]:
    visible = obs.get("visible") or {}
    rows = visible.get("board") or []
    size = int(visible.get("size") or len(rows) or 15)
    cells = [EMPTY] * (size * size)
    for y, row in enumerate(rows[:size]):
        for x, ch in enumerate(str(row)[:size]):
            if ch == "B":
                cells[y * size + x] = BLACK
            elif ch == "W":
                cells[y * size + x] = WHITE
    return cells, size


def _color(obs: dict) -> int:
    you = obs.get("you") or {}
    if you.get("mark") == "W":
        return WHITE
    return BLACK if you.get("seat", 0) == 0 else WHITE


def _five(cells: list[int], size: int, x: int, y: int, color: int) -> bool:
    for dx, dy in _DIRS:
        run = 1
        for sign in (1, -1):
            nx, ny = x + sign * dx, y + sign * dy
            while 0 <= nx < size and 0 <= ny < size and cells[ny * size + nx] == color:
                run += 1
                nx += sign * dx
                ny += sign * dy
        if run >= 5:
            return True
    return False


def _cell_score(cells: list[int], size: int, x: int, y: int, color: int) -> int:
    """假设 color 落在 (x,y)，按四方向连子数与两端开放度打分。"""
    total = 0
    for dx, dy in _DIRS:
        run, open_ends = 1, 0
        for sign in (1, -1):
            nx, ny = x + sign * dx, y + sign * dy
            while 0 <= nx < size and 0 <= ny < size and cells[ny * size + nx] == color:
                run += 1
                nx += sign * dx
                ny += sign * dy
            if 0 <= nx < size and 0 <= ny < size and cells[ny * size + nx] == EMPTY:
                open_ends += 1
        if run >= 5:
            total += _WIN
        elif run == 4:
            total += 100_000 if open_ends == 2 else (12_000 if open_ends == 1 else 0)
        elif run == 3:
            total += 8_000 if open_ends == 2 else (600 if open_ends == 1 else 0)
        elif run == 2:
            total += 400 if open_ends == 2 else 40
        else:
            total += 20 if open_ends == 2 else 4
    return total


def _candidates(cells: list[int], size: int, limit: int | None = None) -> list[tuple[int, int]]:
    """已有棋子周围两格内的空点，按距中心排序保证确定性。"""
    center = (size - 1) / 2
    near: list[tuple[int, int]] = []
    for y in range(size):
        for x in range(size):
            if cells[y * size + x] != EMPTY:
                continue
            found = False
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < size and 0 <= ny < size and cells[ny * size + nx] != EMPTY:
                        found = True
                        break
                if found:
                    break
            if found:
                near.append((x, y))
    if not near:
        near = [(int(center), int(center))] if cells.count(EMPTY) else []
    near.sort(key=lambda p: (abs(p[0] - center) + abs(p[1] - center), p[1], p[0]))
    return near[:limit] if limit else near


def _winning_moves(cells: list[int], size: int, color: int) -> list[tuple[int, int]]:
    out = []
    for x, y in _candidates(cells, size):
        cells[y * size + x] = color
        if _five(cells, size, x, y, color):
            out.append((x, y))
        cells[y * size + x] = EMPTY
    return out


def tier0_random(obs: dict, rng=None) -> dict:
    legal = obs.get("legal_actions") or ["STAY"]
    return {"action": rng.choice(legal) if rng is not None else legal[0]}


def tier1_greedy(obs: dict, rng=None) -> dict:
    legal = obs.get("legal_actions") or ["STAY"]
    if not (obs.get("you") or {}).get("your_turn"):
        return {"action": "STAY" if "STAY" in legal else legal[0]}

    cells, size = _board(obs)
    me = _color(obs)
    opp = 1 - me
    moves = [p for p in (_parse(a, size) for a in legal) if p is not None]

    for x, y in moves:
        cells[y * size + x] = me
        win = _five(cells, size, x, y, me)
        cells[y * size + x] = EMPTY
        if win:
            return {"action": _fmt(x, y)}

    best, best_score = None, -1
    for x, y in moves:
        attack = _cell_score(cells, size, x, y, me)
        block = _cell_score(cells, size, x, y, opp)
        score = attack + int(block * 0.9)
        if score > best_score:
            best, best_score = (x, y), score
    return {"action": _fmt(*best) if best else legal[0]}


def tier2_minimax(obs: dict, rng=None) -> dict:
    legal = obs.get("legal_actions") or ["STAY"]
    if not (obs.get("you") or {}).get("your_turn"):
        return {"action": "STAY" if "STAY" in legal else legal[0]}

    cells, size = _board(obs)
    me = _color(obs)
    opp = 1 - me

    wins = _winning_moves(cells, size, me)
    if wins:
        return {"action": _fmt(*wins[0])}

    blocks = _winning_moves(cells, size, opp)
    if blocks:
        return {"action": _fmt(*blocks[0])}

    center = (size - 1) / 2
    ranked = sorted(
        _candidates(cells, size),
        key=lambda p: (
            -(_cell_score(cells, size, p[0], p[1], me) + int(0.9 * _cell_score(cells, size, p[0], p[1], opp))),
            abs(p[0] - center) + abs(p[1] - center),
        ),
    )[:12]

    best, best_val = ranked[0], -float("inf")
    for x, y in ranked:
        cells[y * size + x] = me
        mine = _cell_score(cells, size, x, y, me)
        opp_ranked = sorted(
            _candidates(cells, size),
            key=lambda p: -_cell_score(cells, size, p[0], p[1], opp),
        )[:10]
        reply = 0
        reply_win = False
        for ox, oy in opp_ranked:
            cells[oy * size + ox] = opp
            if _five(cells, size, ox, oy, opp):
                reply_win = True
                cells[oy * size + ox] = EMPTY
                break
            reply = max(reply, _cell_score(cells, size, ox, oy, opp))
            cells[oy * size + ox] = EMPTY
        cells[y * size + x] = EMPTY

        val = -_WIN if reply_win else mine - 0.85 * reply
        val += 2 * (abs(x - center) + abs(y - center)) * -1
        if val > best_val:
            best, best_val = (x, y), val
    return {"action": _fmt(*best)}


BOTS = {
    "gomoku_random": tier0_random,
    "gomoku_greedy": tier1_greedy,
    "gomoku_minimax": tier2_minimax,
}
