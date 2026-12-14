INF = 1 << 60
_TBL = bytes.maketrans(b"#123456789", b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09")


def solve(data: str) -> str:
    toks = data.split()
    R = int(toks[0]); C = int(toks[1])
    W = C + 2
    grid = "".join(toks[2:2 + R]).encode().translate(_TBL)
    cost = bytearray((R + 2) * W)
    off = 0
    for r in range(1, R + 1):
        base = r * W + 1
        cost[base:base + C] = grid[off:off + C]
        off += C
    p = 2 + R
    s = (int(toks[p]) + 1) * W + int(toks[p + 1]) + 1
    t = (int(toks[p + 2]) + 1) * W + int(toks[p + 3]) + 1
    if s == t:
        return "0"

    dist = [INF] * len(cost)
    dist[s] = 0
    buckets = [[s], [], [], [], [], [], [], [], [], []]
    pending = 1
    cur = 0
    while pending:
        b = buckets[0]
        if not b:
            buckets.append(buckets.pop(0))
            cur += 1
            continue
        while b:
            u = b.pop()
            pending -= 1
            if dist[u] != cur:
                continue
            if u == t:
                return str(cur)
            v = u - 1
            w = cost[v]
            if w:
                nd = cur + w
                if nd < dist[v]:
                    dist[v] = nd
                    buckets[w].append(v)
                    pending += 1
            v = u + 1
            w = cost[v]
            if w:
                nd = cur + w
                if nd < dist[v]:
                    dist[v] = nd
                    buckets[w].append(v)
                    pending += 1
            v = u - W
            w = cost[v]
            if w:
                nd = cur + w
                if nd < dist[v]:
                    dist[v] = nd
                    buckets[w].append(v)
                    pending += 1
            v = u + W
            w = cost[v]
            if w:
                nd = cur + w
                if nd < dist[v]:
                    dist[v] = nd
                    buckets[w].append(v)
                    pending += 1
    return "-1"
