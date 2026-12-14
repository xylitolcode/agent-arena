"""隐藏用例的加载与判定（可信包内代码，会被拷进评测沙箱，不接触提交源码）。

harness 约定：
  load_tests(tests_dir) -> [{name: str, input: any, expected: str}]
  is_correct(actual, expected) -> bool

本题 input 是整数 n（JSON number 原样透传给 solve），expected 是十进制数字字符串。
"""
from __future__ import annotations

import json
from pathlib import Path


def load_tests(tests_dir: str) -> list[dict]:
    root = Path(tests_dir)
    cases: list[dict] = []
    for p in sorted(root.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        cases.append({
            "name": data.get("name") or p.stem,
            "input": data["input"],
            "expected": str(data["expected"]).strip(),
        })
    if not cases:
        raise RuntimeError("empty hidden test set")
    return cases


def is_correct(actual: object, expected: str) -> bool:
    return str(actual).strip() == str(expected).strip()
