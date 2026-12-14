"""生成隐藏用例：公式算期望值，小范围再用暴力解交叉验证。

    python build_cases.py

小 n 一律走暴力（range(1,n+1) 的 bin().count("1") 累加），公式只负责大数；
两边对不上直接抛异常，别把错期望写进题库。
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = HERE / "tests"


def brute(n: int) -> int:
    return sum(bin(k).count("1") for k in range(1, n + 1))


def formula(n: int) -> int:
    m, total, i = n + 1, 0, 0
    while (1 << i) <= n:
        half = 1 << i
        cycle = half << 1
        total += (m // cycle) * half
        rem = m % cycle
        total += max(0, rem - half)
        i += 1
    return total


def main() -> None:
    for n in list(range(0, 3000)) + [10**4, 10**5]:
        assert formula(n) == brute(n), f"公式与暴力不一致: n={n}"

    cases = [
        ("case-01-one", 1),
        ("case-02-two", 2),
        ("case-03-three", 3),
        ("case-04-four", 4),
        ("case-05-five", 5),
        ("case-06-eight", 8),
        ("case-07-ten", 10),
        ("case-08-hundred", 100),
        ("case-09-thousand", 1000),
        ("case-10-million", 10**6),
        ("case-11-billion", 10**9),
        ("case-12-1e12", 10**12),
        ("case-13-1e15", 10**15),
        ("case-14-1e18", 10**18),
        ("case-15-1e18-minus-1", 10**18 - 1),
        ("case-16-2pow59", 2**59),
        ("case-17-mixed", 123456789012345678),
    ]
    TESTS.mkdir(parents=True, exist_ok=True)
    for old in TESTS.glob("*.json"):
        old.unlink()
    for idx, (name, n) in enumerate(cases, start=1):
        payload = {"name": name, "input": n, "expected": str(formula(n))}
        (TESTS / f"case-{idx:02d}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    print(f"wrote {len(cases)} cases")
    for n in (10**18,):
        print("n=1e18 ->", formula(n))


if __name__ == "__main__":
    main()
