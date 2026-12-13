"""标准 ELO 计分：起始 1600，K=16（参考 AI Arena）。"""
from __future__ import annotations

START_RATING = 1600
K_FACTOR = 16


def expected_score(rating_a: float, rating_b: float) -> float:
    """A 对 B 的期望得分（0~1）。"""
    return 1.0 / (1.0 + 10 ** ((rating_b - rating_a) / 400))


def update(rating_a: float, rating_b: float, score_a: float, k: int = K_FACTOR) -> tuple[float, float]:
    """按 A 实际得分(胜1/平0.5/负0)更新双方 rating，返回 (new_a, new_b)。"""
    ea = expected_score(rating_a, rating_b)
    eb = 1 - ea
    new_a = rating_a + k * (score_a - ea)
    new_b = rating_b + k * ((1 - score_a) - eb)
    return round(new_a, 2), round(new_b, 2)
