"""老金自测用五子棋 bot：纯启发式，抢五 / 堵五 / 抢活四 / 堵活四 / 活三。

输入 obs，返回 {"action": "A1"..}。不用搜索，50ms 限时内稳定。
"""

SIZE = 15
DIRS = ((1, 0), (0, 1), (1, 1), (1, -1))

# 分值：自己成五 > 堵对方成五 > 活四 > 冲四 > 活三 ...
SCORE = {
    "five": 10_000_000,
    "open4": 1_000_000,
    "four": 60_000,
    "open3": 20_000,
    "three": 1_500,
    "open2": 600,
    "two": 100,
    "one": 8,
}


def _cell(board, x, y):
    if 0 <= x < SIZE and 0 <= y < SIZE:
        return board[y][x]
    return "#"  # 越界当墙


def _line(board, x, y, dx, dy, mark):
    """在 (x,y) 落 mark 后，四个方向里这一条线的形态。"""
    count = 1
    open_ends = 0
    for sign in (1, -1):
        cx, cy = x + dx * sign, y + dy * sign
        run = 0
        while _cell(board, cx, cy) == mark:
            run += 1
            cx += dx * sign
            cy += dy * sign
        count += run
        if _cell(board, cx, cy) == ".":
            open_ends += 1
    return count, open_ends


def _point_score(board, x, y, mark):
    total = 0
    for dx, dy in DIRS:
        count, open_ends = _line(board, x, y, dx, dy, mark)
        if count >= 5:
            total += SCORE["five"]
        elif count == 4:
            total += SCORE["open4"] if open_ends == 2 else (SCORE["four"] if open_ends == 1 else 0)
        elif count == 3:
            total += SCORE["open3"] if open_ends == 2 else (SCORE["three"] if open_ends == 1 else 0)
        elif count == 2:
            total += SCORE["open2"] if open_ends == 2 else (SCORE["two"] if open_ends == 1 else 0)
        elif count == 1 and open_ends == 2:
            total += SCORE["one"]
    return total


def _candidates(board):
    """只考虑已有棋子附近两格，开局给天元。"""
    stones = [(x, y) for y in range(SIZE) for x in range(SIZE) if board[y][x] != "."]
    if not stones:
        return [(SIZE // 2, SIZE // 2)]
    seen = set()
    out = []
    for sx, sy in stones:
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                x, y = sx + dx, sy + dy
                if 0 <= x < SIZE and 0 <= y < SIZE and board[y][x] == "." and (x, y) not in seen:
                    seen.add((x, y))
                    out.append((x, y))
    return out


def handler(obs, rng=None):
    visible = obs.get("visible") or {}
    board = visible.get("board") or []
    me = (obs.get("you") or {}).get("mark", "B")
    opp = "W" if me == "B" else "B"
    legal = obs.get("legal_actions") or []

    if len(board) != SIZE:
        return {"action": legal[0] if legal else "H8"}
    if not legal:
        return {"action": "STAY"}

    best = None
    best_score = -1
    for x, y in _candidates(board):
        action = f"{chr(ord('A') + x)}{y + 1}"
        if action not in legal:
            continue
        mine = _point_score(board, x, y, me)
        theirs = _point_score(board, x, y, opp)
        # 自己成杀优先；否则重防守（0.9 权重让“堵”稍低于“抢”，但同分时先堵）
        score = mine + int(theirs * 0.9)
        if score > best_score:
            best_score = score
            best = action

    return {"action": best or legal[0]}
