"""参考解（Dijkstra）。仅用于造隐藏用例与平台自检，不对外下发。"""
from __future__ import annotations

import heapq


def solve(data: str) -> str:
    lines = data.strip("\n").splitlines()
    if not lines:
        return "-1"
    r, c = map(int, lines[0].split())
    grid = [list(lines[1 + i].strip()) for i in range(r)]
    sr, sc, gr, gc = map(int, lines[1 + r].split())
    if (sr, sc) == (gr, gc):
        return "0"

    inf = float("inf")
    dist = [[inf] * c for _ in range(r)]
    dist[sr][sc] = 0
    pq = [(0, sr, sc)]
    while pq:
        d, x, y = heapq.heappop(pq)
        if d != dist[x][y]:
            continue
        if (x, y) == (gr, gc):
            return str(d)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] != "#":
                nd = d + int(grid[nx][ny])
                if nd < dist[nx][ny]:
                    dist[nx][ny] = nd
                    heapq.heappush(pq, (nd, nx, ny))
    return "-1"
