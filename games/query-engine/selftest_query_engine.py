"""query-engine 题包自检：生成器确定性、参考实现与期望一致、判题口径。

python games/query-engine/selftest_query_engine.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import generator  # noqa: E402
import judge  # noqa: E402
import reference  # noqa: E402


def main() -> None:
    tests = judge.load_tests(str(HERE / "tests"))
    assert len(tests) == 10, f"用例数应为 10，实际 {len(tests)}"

    # 生成器确定性
    case = json.loads((HERE / "tests" / "case-01.json").read_text(encoding="utf-8"))
    a = generator.build_case(case["gen"])
    b = generator.build_case(case["gen"])
    assert a == b, "生成器不确定"

    total = 0.0
    for c in tests:
        t0 = time.time()
        out = reference.solve(c["input"])
        dt = (time.time() - t0) * 1000
        total += dt
        assert judge.is_correct(out, c["expected"]), f"{c['name']} 参考实现与期望不一致"
        print(f"{c['name']}: {dt:7.1f} ms  input={len(c['input']) / 1e6:.2f}MB  "
              f"lines={out.count(chr(10)) + 1}")

    # 判题容忍首尾空白与 CRLF，但不容忍内容差异
    assert judge.is_correct(" a|b \r\n", "a|b")
    assert not judge.is_correct("a|c", "a|b")
    print(f"selftest_query_engine: all green（参考实现合计 {total:.0f} ms，超出 2000ms/用例属正常，"
          f"它按查询重算、不做缓存）")


if __name__ == "__main__":
    main()
