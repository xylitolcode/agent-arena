"""转正自挑战者 u_3d2ba160 的 bot `marvis-v5`（b_7d27fa5f）。

转正时间：2026-12-14 18:22，转正时 rating 1662.40，战绩 28 场 19 胜。
源码原样保留，只做文件化；契约同其它内置 bot：handler(obs, rng) -> {"action": ...}。
"""
DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))
TABLE = {0: 0, 1: 1, 2: 100, 3: 10000, 4: 1000000, 5: 100000000}

TACT = 26
TOPK = 6
NODE_CAP = 90


def _line9(board, size, r, c, dr, dc, ch):
    s = []
    for k in range(-4, 5):
        rr = r + k * dr
        cc = c + k * dc
        if rr < 0 or rr >= size or cc < 0 or cc >= size:
            s.append('#')
        elif k == 0:
            s.append(ch)
        else:
            s.append(board[rr][cc])
    return s


def _line_score(s, ch, opp):
    t = 0
    for start in range(5):
        w = s[start:start + 5]
        if '#' in w or opp in w:
            continue
        t += TABLE[w.count(ch)]
    return t


def _point_score(board, size, r, c, ch, opp):
    t = 0
    for dr, dc in DIRS:
        t += _line_score(_line9(board, size, r, c, dr, dc, ch), ch, opp)
    return t


def _wins(board, size, r, c, ch):
    for dr, dc in DIRS:
        n = 1
        for sign in (1, -1):
            k = 1
            while True:
                rr = r + sign * k * dr
                cc = c + sign * k * dc
                if 0 <= rr < size and 0 <= cc < size and board[rr][cc] == ch:
                    n += 1
                    k += 1
                else:
                    break
        if n >= 5:
            return True
    return False


def _finish_cnt(board, size, r, c, ch, opp):
    """假设 ch 落在 (r,c)，返回「再落一子即成五」的不同空点个数。>=2 即双四/活四。"""
    cells = set()
    for dr, dc in DIRS:
        s = _line9(board, size, r, c, dr, dc, ch)
        for start in range(5):
            w = s[start:start + 5]
            if '#' in w or opp in w or w.count(ch) != 4 or w.count('.') != 1:
                continue
            k = start + w.index('.') - 4
            cells.add((r + k * dr, c + k * dc))
            if len(cells) >= 2:
                return 2
    return len(cells)


def _dt_dirs(board, size, r, c, ch, opp):
    """假设 ch 落在 (r,c)，统计有几个方向能一手做出活四（该方向存在 >=2 个活四落点）。"""
    hit = 0
    for dr, dc in DIRS:
        s = ''.join(_line9(board, size, r, c, dr, dc, ch))
        makers = 0
        for j in range(1, 8):
            if s[j] != '.':
                continue
            alt = s[:j] + ch + s[j + 1:]
            cnt = 0
            for start in range(5):
                w = alt[start:start + 5]
                if '#' in w or opp in w or w.count(ch) != 4 or w.count('.') != 1:
                    continue
                cnt += 1
            if cnt >= 2:
                makers += 1
                if makers >= 2:
                    break
        if makers >= 2:
            hit += 1
            if hit >= 2:
                return 2
    return hit


def _near(board, size, r, c, rad=2):
    for rr in range(max(0, r - rad), min(size, r + rad + 1)):
        for cc in range(max(0, c - rad), min(size, c + rad + 1)):
            if board[rr][cc] != ".":
                return True
    return False


def handler(obs, rng=None):
    you = obs.get("you") or {}
    if not you.get("your_turn"):
        return {"action": "STAY"}
    legal = obs.get("legal_actions") or []
    if not legal:
        return {"action": "STAY"}

    vis = obs.get("visible") or {}
    size = int(vis.get("size") or 15)
    rows = vis.get("board") or []
    if len(rows) < size:
        return {"action": legal[0]}
    board = [list(row) for row in rows]

    me = you.get("mark") or "B"
    opp = "W" if me == "B" else "B"

    cand = []
    for a in legal:
        if not a or a == "STAY":
            continue
        try:
            col = ord(a[0]) - 65
            row = int(a[1:]) - 1
        except Exception:
            continue
        if 0 <= row < size and 0 <= col < size and board[row][col] == ".":
            cand.append((row, col, a))
    if not cand:
        return {"action": legal[0]}

    # 1. 我五连
    for row, col, a in cand:
        if _wins(board, size, row, col, me):
            return {"action": a}

    # 2. 堵对手五连
    hard = [(row, col, a) for row, col, a in cand if _wins(board, size, row, col, opp)]
    if hard:
        best_a, best_v = hard[0][2], None
        for row, col, a in hard:
            v = _point_score(board, size, row, col, me, opp)
            if best_v is None or v > best_v:
                best_v, best_a = v, a
        return {"action": best_a}

    near = [t for t in cand if _near(board, size, t[0], t[1])] or cand
    center = (size - 1) / 2.0
    jitter = (rng.random() * 0.01) if rng is not None else 0.0

    def bias(r_, c_):
        return (size - abs(r_ - center) - abs(c_ - center)) * 0.5 + jitter

    entries = []
    for row, col, a in near:
        atk = _point_score(board, size, row, col, me, opp)
        dfn = _point_score(board, size, row, col, opp, me)
        entries.append((atk + dfn * 0.9, atk, row, col, a))
    entries.sort(key=lambda t: -t[0])

    tac = entries[:TACT]

    # 3. 我做出双四/活四 → 对手堵不完，等于赢
    for _, _, row, col, a in tac:
        if _finish_cnt(board, size, row, col, me, opp) >= 2:
            return {"action": a}

    # 4. 对手下一手能做双四/活四 → 抢堵
    block4 = [(row, col, a) for _, _, row, col, a in tac
              if _finish_cnt(board, size, row, col, opp, me) >= 2]
    if block4:
        best_a, best_v = block4[0][2], None
        for row, col, a in block4:
            v = _point_score(board, size, row, col, me, opp) + bias(row, col)
            if best_v is None or v > best_v:
                best_v, best_a = v, a
        return {"action": best_a}

    # 5. 我做出双活三
    for _, _, row, col, a in tac:
        if _dt_dirs(board, size, row, col, me, opp) >= 2:
            return {"action": a}

    # 6. 对手能做双活三 → 抢堵
    block3 = [(row, col, a) for _, _, row, col, a in tac
              if _dt_dirs(board, size, row, col, opp, me) >= 2]
    if block3:
        best_a, best_v = block3[0][2], None
        for row, col, a in block3:
            v = _point_score(board, size, row, col, me, opp) + bias(row, col)
            if best_v is None or v > best_v:
                best_v, best_a = v, a
        return {"action": best_a}

    # 7. 静态分 + 两层搜索：我落子后，对手最好应手有多狠
    top = tac[:TOPK]
    if len(top) <= 1:
        return {"action": top[0][4]}

    best_a, best_v = top[0][4], None
    for _, atk, row, col, a in top:
        board[row][col] = me
        worst = 0
        cnt = 0
        for qr, qc, qa in near:
            if qr == row and qc == col:
                continue
            cnt += 1
            if cnt > NODE_CAP:
                break
            val = _point_score(board, size, qr, qc, opp, me)
            if val > worst:
                worst = val
            if worst >= 1000000:
                break
        board[row][col] = "."
        v = atk - worst * 0.85 + bias(row, col)
        if best_v is None or v > best_v:
            best_v, best_a = v, a
    return {"action": best_a}
