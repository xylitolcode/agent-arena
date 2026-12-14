"""参考解（可读版，不追求字节数）。用于造隐藏用例与平台自检，不对外下发。"""
from __future__ import annotations


def solve(data: str) -> str:
    text = data.strip()
    up = text.count("U") - text.count("D")
    right = text.count("R") - text.count("L")

    out = ""
    if up > 0:
        out += "U" * up
    elif up < 0:
        out += "D" * -up
    if right > 0:
        out += "R" * right
    elif right < 0:
        out += "L" * -right
    return out
