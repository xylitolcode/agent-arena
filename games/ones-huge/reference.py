"""参考解：二进制字符串输入，输出 1..n 的二进制 1 总数 mod 1e9+7，O(L)。

推导（m = n+1）：
  第 i 位贡献 = (m >> (i+1)) << i  +  max(0, (m mod 2^(i+1)) - 2^i)
  两项分别化简：
    Σ_i (m>>(i+1))<<i = Σ_j b_j * j * 2^(j-1)
    max 项只在 b_i=1 时非零，此时 = m mod 2^i
  所以 total = Σ_{b_j=1} j*2^(j-1) + Σ_{b_i=1} (m mod 2^i)，全部可以边扫低位边累加。
"""
M = 1000000007


def solve(s):
    s = (s or "").strip()
    bits = s.lstrip("0") or "0"
    if bits == "0":
        return "0"

    # m = n + 1
    arr = list(bits)
    i = len(arr) - 1
    while i >= 0 and arr[i] == "1":
        arr[i] = "0"
        i -= 1
    if i < 0:
        arr.insert(0, "1")
    else:
        arr[i] = "1"

    L = len(arr)
    total = 0
    r = 0          # m mod 2^i (mod M)
    pw = 1         # 2^i mod M
    prev = 1       # 2^(i-1) mod M
    for i in range(L):
        if arr[L - 1 - i] == "1":
            total += i * prev       # j*2^(j-1)
            total += r              # m mod 2^i
            r += pw
        prev = pw
        pw = pw * 2 % M
        r %= M
    return str(total % M)
