"""生成隐藏用例。

    python build_cases.py

期望值三路交叉：参考解（O(L) 扫描）、大整数朴素式（O(L²)，只在小 L 上用）、
以及 2^k / 2^k-1 的闭式解。三路对不上就直接抛，别把错期望写进题库。
"""
from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = HERE / "tests"
M = 1000000007

import sys
sys.path.insert(0, str(HERE))
import reference  # noqa: E402


def slow_bigint(s: str) -> str:
    n = int(s, 2)
    m = n + 1
    tot = 0
    for i in range(m.bit_length()):
        tot = (tot + ((m >> (i + 1)) << i) + max(0, (m % (1 << (i + 1))) - (1 << i))) % M
    return str(tot % M)


def rnd(L: int, seed: int) -> str:
    rng = random.Random(seed)
    return "1" + "".join(rng.choice("01") for _ in range(L - 1))


def closed_ones(k: int) -> str:
    """n = 2^k - 1 时总数 = k * 2^(k-1)"""
    return str(k * pow(2, k - 1, M) % M)


def closed_pow2(k: int) -> str:
    """n = 2^k 时总数 = k * 2^(k-1) + 1"""
    return str((k * pow(2, k - 1, M) + 1) % M)


def main() -> None:
    # 1) 小 n 与暴力交叉
    def brute(n: int) -> str:
        return str(sum(bin(k).count("1") for k in range(1, n + 1)) % M)

    for n in range(1, 2000):
        s = bin(n)[2:]
        assert reference.solve(s) == brute(n) == slow_bigint(s), f"小 n 不一致: {n}"

    cases: list[tuple[str, str]] = [
        ("case-01-one", "1"),
        ("case-02-two", "10"),
        ("case-03-three", "11"),
        ("case-04-four", "100"),
        ("case-05-five", "101"),
        ("case-06-eight", "1000"),
        ("case-07-255", "1" * 8),
        ("case-08-2pow64-minus1", "1" * 64),
        ("case-09-2pow63", "1" + "0" * 63),
        ("case-10-rnd200", rnd(200, 10)),
        ("case-11-rnd2000", rnd(2000, 11)),
        ("case-12-ones2000", "1" * 2000),
        ("case-13-rnd20000", rnd(20000, 13)),
        ("case-14-ones20000", "1" * 20000),
        ("case-15-rnd200000", rnd(200000, 15)),
        ("case-16-ones200000", "1" * 200000),
    ]

    TESTS.mkdir(parents=True, exist_ok=True)
    for old in TESTS.glob("*.json"):
        old.unlink()

    for idx, (name, s) in enumerate(cases, start=1):
        exp = reference.solve(s)
        # 小 L 再用朴素式对一遍
        if len(s) <= 2000:
            assert exp == slow_bigint(s), f"大整数式不一致: {name}"
        # 闭式用例对一遍
        if set(s) == {"1"}:
            assert exp == closed_ones(len(s)), f"全 1 闭式不一致: {name}"
        if s == "1" + "0" * (len(s) - 1):
            assert exp == closed_pow2(len(s) - 1), f"2^k 闭式不一致: {name}"
        payload = {"name": name, "input": s, "expected": exp}
        (TESTS / f"case-{idx:02d}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    print(f"wrote {len(cases)} cases")
    print("1e18 位数对照：", reference.solve(bin(10**18)[2:]))


if __name__ == "__main__":
    main()
