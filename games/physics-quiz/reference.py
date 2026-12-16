"""参考解：题库答案表 + id 解析（平台自检/造用例用，不对外下发）。

真实挑战者是自己解题、把答案编进源码；这里只是出题人的标准答案。
"""
from __future__ import annotations

KEY = {
    "Q1": "C", "Q2": "A", "Q3": "False", "Q4": "True",
    "Q5": "C", "Q6": "False", "Q7": "ABD", "Q8": "C",
    "Q9": "ACD", "Q10": "False", "Q11": "C", "Q12": "ABD",
}


def solve(data: str) -> str:
    return KEY.get(data.split('"id":')[1].split('"')[1], "")
