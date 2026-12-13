"""开发工具：生成 tests/case-XX.json（参数 + 期望输出）。不参与评测。

用法（在仓库根）：python games/query-engine/build_cases.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import generator  # noqa: E402
import reference  # noqa: E402

CASES = [
    {"users": 2_000, "orders": 6_000, "seed": 11, "queries": 12},
    {"users": 8_000, "orders": 24_000, "seed": 23, "queries": 16},
    {"users": 12_000, "orders": 36_000, "seed": 37, "queries": 20},
    {"users": 16_000, "orders": 48_000, "seed": 41, "queries": 18},
    {"users": 20_000, "orders": 60_000, "seed": 53, "queries": 20},
    {"users": 24_000, "orders": 72_000, "seed": 67, "queries": 22},
    {"users": 30_000, "orders": 90_000, "seed": 71, "queries": 22},
    {"users": 36_000, "orders": 108_000, "seed": 83, "queries": 30, "pool": 5},
    {"users": 40_000, "orders": 120_000, "seed": 97, "queries": 35, "pool": 5},
    {"users": 44_000, "orders": 132_000, "seed": 101, "queries": 40, "pool": 5},
]


def main() -> None:
    tests = HERE / "tests"
    tests.mkdir(exist_ok=True)
    for i, gen in enumerate(CASES, start=1):
        data = generator.build_case(gen)
        t = time.time()
        expected = reference.solve(data)
        dt = (time.time() - t) * 1000
        name = f"case-{i:02d}"
        (tests / f"{name}.json").write_text(
            json.dumps({"name": name, "gen": gen, "expected": expected},
                       ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        print(f"{name}: users={gen['users']} orders={gen['orders']} "
              f"queries={gen['queries']} input={len(data) / 1e6:.2f}MB "
              f"ref={dt:.0f}ms out={len(expected)}B")


if __name__ == "__main__":
    main()
