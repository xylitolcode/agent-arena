"""转正自挑战者 u_3d2ba160 的 bot `marvis-ddz-v1`（b_7306f784）。

转正时间：2026-12-14 18:22，转正时 rating 1644.60，战绩 12 场 9 胜。
源码原样保留，只做文件化；契约同其它内置 bot：handler(obs, rng) -> {"action": ...}。
"""
"""斗地主决策引擎 —— marvis 挑战者 bot 内核"""
from collections import Counter

CV = {'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'T':10,'J':11,'Q':12,'K':13,'A':14,'2':15,'x':16,'X':17}

def classify(s):
    """点数字符串 -> (type, main, size)"""
    vals = [CV[ch] for ch in s]
    cnt = Counter(vals)
    n = len(vals)
    ks = sorted(cnt)
    if n == 2 and set(ks) == {16, 17}:
        return ('rocket', 17, 2)
    if n == 4 and len(cnt) == 1:
        return ('bomb', ks[0], 4)
    if n == 1:
        return ('single', ks[0], 1)
    if n == 2 and len(cnt) == 1:
        return ('pair', ks[0], 2)
    if n == 3 and len(cnt) == 1:
        return ('trio', ks[0], 3)
    fours = [k for k in ks if cnt[k] == 4]
    trios = [k for k in ks if cnt[k] == 3]
    pairs = [k for k in ks if cnt[k] == 2]
    singles = [k for k in ks if cnt[k] == 1]
    if n == 4 and len(trios) == 1 and len(singles) == 1:
        return ('trio1', trios[0], 4)
    if n == 5 and len(trios) == 1 and len(pairs) == 1:
        return ('trio2', trios[0], 5)
    if n == 6 and len(fours) == 1 and len(singles) == 2:
        return ('four2', fours[0], 6)
    if n == 8 and len(fours) == 1 and len(pairs) == 2:
        return ('four2p', fours[0], 8)
    if n >= 5 and all(cnt[k] == 1 for k in ks) and max(ks) < 15 and ks[-1] - ks[0] == n - 1:
        return ('straight', ks[0], n)
    if n >= 6 and n % 2 == 0 and all(cnt[k] == 2 for k in ks) and max(ks) < 15 and ks[-1] - ks[0] == len(ks) - 1:
        return ('pairchain', ks[0], n)
    if len(ks) >= 2 and all(cnt[k] == 3 for k in ks) and max(ks) < 15 and ks[-1] - ks[0] == len(ks) - 1:
        return ('plane', ks[0], n)
    # 飞机带牌
    if trios and max(trios) < 15:
        best, cur = [], [trios[0]]
        for a, b in zip(trios, trios[1:]):
            if b == a + 1:
                cur.append(b)
            else:
                if len(cur) > len(best): best = cur
                cur = [b]
        if len(cur) > len(best): best = cur
        k = len(best)
        if k >= 2 and n == 4 * k and not fours:
            return ('plane1', best[0], n)
        if k >= 2 and n == 5 * k:
            return ('plane2', best[0], n)
    return ('unknown', max(vals), n)


def _greedy_fallback(c):
    """节点预算耗尽时的廉价估计"""
    cnt = list(c)
    h = 0
    if cnt[16] and cnt[17]:
        cnt[16] -= 1; cnt[17] -= 1; h += 1
    for v in range(3, 16):
        if cnt[v] == 4:
            cnt[v] = 0; h += 1
    for v in range(3, 16):
        if cnt[v] == 3:
            cnt[v] = 0; h += 1
    for v in range(3, 16):
        while cnt[v] >= 2:
            # 尝试并入连对
            L = 0
            x = v
            while x < 15 and cnt[x] >= 2:
                L += 1; x += 1
            if L >= 3:
                for y in range(v, v + L): cnt[y] -= 2
                h += 1
            else:
                cnt[v] -= 2; h += 1
    for v in range(3, 18):
        while cnt[v] > 0:
            # 尝试顺子
            L = 0; x = v
            while x < 15 and cnt[x] > 0:
                L += 1; x += 1
            if L >= 5:
                for y in range(v, v + L): cnt[y] -= 1
                h += 1
            else:
                cnt[v] -= 1; h += 1
    return h


def min_hands(vals, node_budget=400):
    """最少手数估计（含最小牌的牌型枚举 + memo）"""
    c = [0] * 18
    for v in vals: c[v] += 1
    memo = {}
    nb = [0]

    def rec(cc):
        key = tuple(cc)
        r = memo.get(key)
        if r is not None: return r
        nb[0] += 1
        if nb[0] > node_budget:
            r = _greedy_fallback(cc)
            memo[key] = r
            return r
        total = 0
        lo = -1
        for i in range(3, 18):
            if cc[i] > 0:
                total += cc[i]
                if lo < 0: lo = i
        if total == 0:
            memo[key] = 0
            return 0
        best = total
        # 单
        cc[lo] -= 1; v = 1 + rec(cc); cc[lo] += 1
        if v < best: best = v
        # 对
        if cc[lo] >= 2:
            cc[lo] -= 2; v = 1 + rec(cc); cc[lo] += 2
            if v < best: best = v
        # 三 / 三带一 / 三带二
        if cc[lo] >= 3:
            cc[lo] -= 3
            v = 1 + rec(cc)
            if v < best: best = v
            for j in range(3, 18):
                if cc[j] == 1:
                    cc[j] -= 1; v = 1 + rec(cc); cc[j] += 1
                    if v < best: best = v
                elif cc[j] == 2:
                    cc[j] -= 2; v = 1 + rec(cc); cc[j] += 2
                    if v < best: best = v
            cc[lo] += 3
        # 炸弹
        if cc[lo] == 4:
            cc[lo] -= 4; v = 1 + rec(cc); cc[lo] += 4
            if v < best: best = v
        # 顺子
        if lo < 15:
            L = 0; x = lo
            while x < 15 and cc[x] >= 1:
                L += 1; x += 1
            for ln in range(5, L + 1):
                for y in range(lo, lo + ln): cc[y] -= 1
                v = 1 + rec(cc)
                for y in range(lo, lo + ln): cc[y] += 1
                if v < best: best = v
        # 连对
        if lo < 15:
            L = 0; x = lo
            while x < 15 and cc[x] >= 2:
                L += 1; x += 1
            for ln in range(3, L + 1):
                for y in range(lo, lo + ln): cc[y] -= 2
                v = 1 + rec(cc)
                for y in range(lo, lo + ln): cc[y] += 2
                if v < best: best = v
        # 飞机
        if lo < 15:
            L = 0; x = lo
            while x < 15 and cc[x] >= 3:
                L += 1; x += 1
            for ln in range(2, L + 1):
                for y in range(lo, lo + ln): cc[y] -= 3
                v = 1 + rec(cc)
                if v < best: best = v
                # 带单
                for j in range(3, 18):
                    if cc[j] >= 1:
                        cc[j] -= 1; v = 1 + rec(cc); cc[j] += 1
                        if v < best: best = v
                # 带对
                for j in range(3, 18):
                    if cc[j] >= 2:
                        cc[j] -= 2; v = 1 + rec(cc); cc[j] += 2
                        if v < best: best = v
                for y in range(lo, lo + ln): cc[y] += 3
        memo[key] = best
        return best

    return rec(c)


def hands_of(hand):
    return min_hands([CV[c] for c in hand])



from collections import Counter

BIG = 10 ** 9


def _vals(cnt_dict):
    out = []
    for v, k in cnt_dict.items():
        if k > 0:
            out.extend([v] * k)
    return out


def hand_power_local(hand):
    """自算牌力，用于叫分兜底"""
    c = Counter(CV[x] for x in hand)
    p = 0
    p += c.get(17, 0) * 6 + c.get(16, 0) * 4
    p += c.get(15, 0) * 2
    p += c.get(14, 0) * 1
    for v in range(3, 16):
        if c.get(v, 0) == 4:
            p += 5
    return p


# ---------------- 叫分 ----------------
def choose_bid(state, priv, legal):
    hp = priv.get('hand_power')
    hand = priv.get('hand') or []
    if hp is None:
        hp = hand_power_local(hand)
    cur = state.get('bid', 0) or 0
    mp = hand_power_local(hand)
    # 综合牌力：引擎分 + 自算结构分
    score = hp + mp * 0.5
    n = len(hand)
    if n == 17:                      # 17 张：常规阈值
        if score >= 24: want = 3
        elif score >= 18: want = 2
        elif score >= 13: want = 1
        else: want = 0
    else:
        want = 0
    best = None
    for a in legal:
        if not a.startswith('BID:'):
            continue
        v = int(a[4:])
        if v == 0:
            continue
        if v <= cur:
            continue
        if v <= want and (best is None or v > best):
            best = v
    if best is not None:
        return 'BID:%d' % best
    if 'BID:0' in legal:
        return 'BID:0'
    return legal[0]


# ---------------- 出牌 ----------------
def choose_play(state, priv, legal):
    me = priv['seat']
    hand = priv['hand']
    role = priv.get('role') or ''
    players = state.get('players') or []
    landlord = state.get('landlord', -1)
    must = state.get('must_beat')
    last = state.get('last_play')
    hand_cnt = Counter(CV[c] for c in hand)
    n_hand = len(hand)
    left = {}
    role_of = {}
    for p in players:
        left[p['seat']] = p['cards_left']
        role_of[p['seat']] = p.get('role') or ''

    plays = [a for a in legal if a.startswith('PLAY:')]
    can_pass = 'PASS' in legal
    if not plays:
        return ('PASS' if can_pass else (legal[0] if legal else 'STAY')), 0

    def is_team(seat):
        if seat == me:
            return True
        if role == 'landlord':
            return False
        return role_of.get(seat) != 'landlord'

    # 1) 一手出完直接赢
    for a in plays:
        if len(a) - 5 == n_hand:
            return a, 0

    par = [(a, a[5:], classify(a[5:])) for a in plays]

    def rest_of(s):
        c = hand_cnt.copy()
        for ch in s:
            c[CV[ch]] -= 1
        return c

    base_h = min_hands(_vals(hand_cnt))
    iters = [0]

    def evaluate(a, s, info, is_lead):
        iters[0] += 1
        typ, main, size = info
        rest = rest_of(s)
        rh = min_hands(_vals(rest))
        opp_min = min([left[k] for k in left if not is_team(k)] or [17])
        mate_left = [left[k] for k in left if k != me and is_team(k)]
        mate_min = min(mate_left) if mate_left else 99

        # 拆牌代价：把手牌里的炸弹/对/三拆开
        split_pen = 0
        cc = Counter(CV[ch] for ch in s)
        for v, k in cc.items():
            if hand_cnt[v] == 4 and k < 4:
                split_pen += 260 if typ != 'bomb' else 0
            elif hand_cnt[v] == 3 and k < 3:
                split_pen += 90
            elif hand_cnt[v] == 2 and k == 1:
                split_pen += 40
        if hand_cnt[16] and hand_cnt[17] and typ != 'rocket' and (16 in cc or 17 in cc):
            split_pen += 150

        score = -rh * 100.0 - main * 1.2 - split_pen

        if typ in ('bomb', 'rocket'):
            score -= 2200
            if opp_min <= 2 and not is_lead:
                score += 1900
        if rh == 0:
            score += 100000
        elif rh == 1:
            score += 220
        if not is_lead:
            # 跟牌：能压到对手就压，对手剩得少更值钱
            if opp_min <= 2:
                score += 260 - main * 2
            if must and typ == must.get('type'):
                score += 12
        else:
            # 领出
            if opp_min == 1 and size == 1:
                # 对手报单时出单张基本白送：必须出就出最大的
                score = -rh * 100.0 - main * 24.0 - split_pen + 300
            if opp_min == 1 and size >= 2:
                score += 80
            if mate_min == 1 and size == 1:
                score += 140
            if size >= 1:
                score += size * 1.5
        return score

    # 跟牌：队友出的牌不压
    if must is not None and last:
        ls = last.get('seat')
        if ls is not None and ls != me and is_team(ls):
            if can_pass:
                return 'PASS', 0

    # 候选筛选：先廉价排序，精算 top N
    def cheap(p):
        a, s, info = p
        typ, main, size = info
        flag = 2 if typ in ('bomb', 'rocket') else 0
        return (flag, main, -size)

    cands = sorted(par, key=cheap)[:26]
    best_a, best_sc = None, -BIG
    lead = must is None
    for a, s, info in cands:
        sc = evaluate(a, s, info, lead)
        if sc > best_sc:
            best_sc, best_a = sc, a

    if not lead:
        # 跟牌：若最优是炸弹而对手还剩很多，考虑过牌
        info = classify(best_a[5:])
        opp_min = min([left[k] for k in left if not is_team(k)] or [17])
        if info[0] in ('bomb', 'rocket') and opp_min > 2 and can_pass:
            return 'PASS', iters[0]
        # 若压牌会把手数打散且对手牌还多，也放过
        if can_pass and opp_min > 6:
            s = best_a[5:]
            rh = min_hands(_vals(rest_of(s)))
            if rh >= base_h and info[0] not in ('bomb', 'rocket'):
                # 压了不减少手数、还耗大牌 -> 牌大就留着
                if info[1] >= 14:
                    return 'PASS', iters[0]
        return best_a, iters[0]

    return best_a, iters[0]


def decide(snap):
    state = snap['state']
    priv = snap['private']
    legal = snap.get('legal_actions') or []
    if not legal:
        return 'STAY', 0
    phase = state.get('phase')
    if phase == 'bid' or any(a.startswith('BID:') for a in legal):
        if any(a.startswith('BID:') for a in legal):
            return choose_bid(state, priv, legal), 0
    if any(a.startswith('PLAY:') for a in legal) or 'PASS' in legal:
        return choose_play(state, priv, legal)
    return legal[0], 0


def handler(obs, rng):
    legal = obs.get("legal_actions") or []
    if not legal:
        return {"action": "STAY"}
    try:
        snap = {"state": obs.get("visible") or {}, "private": obs.get("you") or {}, "legal_actions": legal}
        act, _it = decide(snap)
        if act not in legal:
            act = legal[0]
        return {"action": act}
    except Exception:
        return {"action": legal[0]}
