"""隐藏用例的加载与判定（可信包内代码，只跑在 control-plane 进程，不进评测沙箱）。

用例文件里只存生成参数与期望输出，输入文本由 generator 确定性重建：
同一 gen 在任何机器上都得到同一份数据，仓库也不用塞几十 MB 文本。

harness 约定：
  load_tests(tests_dir) -> [{name: str, input: str, expected: str}]
  is_correct(actual, expected) -> bool
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import generator  # noqa: E402

_CACHE: dict[str, str] = {}


def load_tests(tests_dir: str) -> list[dict]:
    root = Path(tests_dir)
    cases: list[dict] = []
    for p in sorted(root.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        name = data.get("name") or p.stem
        if "gen" in data:
            if name not in _CACHE:
                _CACHE[name] = generator.build_case(data["gen"])
            text = _CACHE[name]
        else:
            text = data["input"]
        cases.append({
            "name": name,
            "input": text,
            "expected": str(data["expected"]).strip(),
        })
    if not cases:
        raise RuntimeError("empty hidden test set")
    return cases


def is_correct(actual: object, expected: str) -> bool:
    got = str(actual).replace("\r\n", "\n").strip()
    want = str(expected).replace("\r\n", "\n").strip()
    return got == want
