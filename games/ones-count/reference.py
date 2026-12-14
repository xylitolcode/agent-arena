"""参考解（可读版）：按位统计 1 的个数，O(log n)。

第 i 位（0 起）在 1..n 里出现的次数：
  cycle = 2^(i+1)，在 n+1 个数字（0..n）里完整的周期有 (n+1)//cycle 个，每周期贡献 2^i 个 1；
  余数 rem = (n+1)%cycle，超过半周期 2^i 的部分也是 1。

注意：本题 forbid_imports，所以连 `from __future__ import annotations` 都不能写。
"""


def solve(n: int) -> str:
    n = int(n)
    if n <= 0:
        return "0"
    m = n + 1
    total = 0
    i = 0
    while (1 << i) <= n:
        half = 1 << i
        cycle = half << 1
        total += (m // cycle) * half
        rem = m % cycle
        if rem > half:
            total += rem - half
        i += 1
    return str(total)
