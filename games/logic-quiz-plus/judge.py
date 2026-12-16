"""隐藏用例的加载与判定（可信包内代码，跑在 control-plane 进程里，不进沙箱）。

这张卷子三种题型混排：
  single / multi —— 比较选项字母（同 math-quiz）
  judge          —— 比较 True / False

harness 约定：
  load_tests(tests_dir) -> [{name, input, expected, points}]
  is_correct(actual, expected) -> bool
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_LETTERS = "ABCDE"
_TRUE = {"true", "t", "1", "yes", "正确", "对", "√", "✓"}
_FALSE = {"false", "f", "0", "no", "错误", "错", "×", "✗"}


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


def _bool(text: object) -> bool | None:
    """判断题的写法归一：True/true/T/正确/√ → True，False/false/F/错误/× → False。"""
    s = str(text).strip().strip("`'\"“”‘’。.,").strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    return None


def is_correct(actual: object, expected: str) -> bool:
    want = str(expected).strip()
    if want in ("True", "False"):
        got = _bool(actual)
        return got is not None and got is (want == "True")
    got_key, want_key = _key(actual), _key(want)
    return bool(want_key) and got_key == want_key
