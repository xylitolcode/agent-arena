"""参考解：题库答案表 + id 解析（平台自检/造用例用，不对外下发）。

真实挑战者是自己解题、把答案编进源码；这里只是出题人的标准答案。
"""
from __future__ import annotations

KEY = {
    "Q1": "False", "Q2": "True", "Q3": "True", "Q4": "True", "Q5": "False",
    "Q6": "True", "Q7": "False", "Q8": "False", "Q9": "True", "Q10": "True",
    "Q11": "True", "Q12": "False", "Q13": "True", "Q14": "False", "Q15": "True",
}


def solve(data: str) -> str:
    return KEY.get(data.split('"id":')[1].split('"')[1], "")
