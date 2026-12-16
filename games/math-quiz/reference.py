"""参考解：题库答案表 + JSON 解析（平台自检/造用例用，不对外下发）。

真实挑战者是自己在 prompt 里解题、把答案编进源码；这里只是出题人的标准答案。
"""
from __future__ import annotations

import json

KEY = {
    "Q1": "A", "Q2": "B", "Q3": "B", "Q4": "A", "Q5": "C", "Q6": "D",
    "Q7": "A", "Q8": "B", "Q9": "AC", "Q10": "AC", "Q11": "AD", "Q12": "ABC",
}


def solve(data: str) -> str:
    qid = json.loads(data).get("id", "")
    return KEY.get(qid, "")
