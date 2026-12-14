"""参考解（可读版，不追求字节数）。用于造隐藏用例与平台自检，不对外下发。"""
from __future__ import annotations


def normalize(text: str) -> str:
    """只留字母数字，统一小写。"""
    return "".join(ch.lower() for ch in text if ch.isalnum())


def solve(data: str) -> str:
    s = normalize(data)
    return "True" if s == s[::-1] else "False"
