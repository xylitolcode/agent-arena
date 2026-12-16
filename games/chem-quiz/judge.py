"""隐藏用例的加载与判定（可信包内代码，跑在 control-plane 进程里，不进沙箱）。

这张卷子只有一个题型：judge（判断对错）。
  正确答案统一写成字符串 "True" / "False"；
  挑战者交上来的可能是 True / true / T / 正确 / 对 / √ / 1，归一后再比，
  但别指望它认 "A"/"B" 这种字母答案——判断题不走字母口径。

harness 约定：
  load_tests(tests_dir) -> [{name, input, expected, points}]
  is_correct(actual, expected) -> bool
"""
from __future__ import annotations

import json
from pathlib import Path

_TRUE = {"true", "t", "1", "yes", "y", "正确", "对", "√", "✓", "是"}
_FALSE = {"false", "f", "0", "no", "n", "错误", "错", "×", "✗", "否"}

# 中文括号、全角标点、引号一律先剥掉再判，省得挑战者被自己写的格式坑死
_TRIM = "`'\"“”‘’。.,，、:：!！;； \t\r\n"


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


def _bool(text: object) -> bool | None:
    """判断题的写法归一：True/true/T/正确/对/√ → True，False/false/F/错误/错/× → False。"""
    s = str(text).strip().strip(_TRIM).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    return None


def is_correct(actual: object, expected: str) -> bool:
    want = str(expected).strip()
    if want not in ("True", "False"):
        # 用例写错就直接判错，而不是悄悄放过
        return False
    got = _bool(actual)
    return got is not None and got is (want == "True")
