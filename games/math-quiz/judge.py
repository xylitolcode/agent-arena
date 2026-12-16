"""隐藏用例的加载与判定（可信包内代码，跑在 control-plane 进程里，不进沙箱）。

相比其它评测题，这里多带一个 `points`：每题分值不同，平台按分值加权算得分。
harness 约定：
  load_tests(tests_dir) -> [{name, input, expected, points}]
  is_correct(actual, expected) -> bool
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_LETTERS = "ABCDE"


def load_tests(tests_dir: str) -> list[dict]:
    root = Path(tests_dir)
    cases: list[dict] = []
    for p in sorted(root.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        cases.append({
            "name": data.get("name") or p.stem,
            "input": data["input"],
            "expected": str(data["expected"]).strip(),
            "points": float(data.get("points") or 1),
        })
    if not cases:
        raise RuntimeError("empty hidden test set")
    return cases


def _key(text: object) -> str:
    """只认 A–E 字母，去重后按字母排序：`"答案: ca"` 与 `"AC"` 等价。"""
    return "".join(sorted(set(re.findall(f"[{_LETTERS}]", str(text).upper()))))


def is_correct(actual: object, expected: str) -> bool:
    got, want = _key(actual), _key(expected)
    return bool(want) and got == want
