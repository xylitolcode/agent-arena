"""参考解（可读版，不追求字节数）。用于造隐藏用例与平台自检，不对外下发。"""
from __future__ import annotations

PAIRS = [
    ("M", 1000), ("CM", 900), ("D", 500), ("CD", 400),
    ("C", 100), ("XC", 90), ("L", 50), ("XL", 40),
    ("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1),
]

VALUE = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def to_roman(n: int) -> str:
    out: list[str] = []
    for sym, val in PAIRS:
        while n >= val:
            out.append(sym)
            n -= val
    return "".join(out)


def to_int(s: str) -> int:
    total = 0
    for i, ch in enumerate(s):
        v = VALUE[ch]
        if i + 1 < len(s) and v < VALUE[s[i + 1]]:
            total -= v
        else:
            total += v
    return total


def solve(data: str) -> str:
    text = data.strip()
    if text.isdigit():
        return to_roman(int(text))
    return str(to_int(text))
