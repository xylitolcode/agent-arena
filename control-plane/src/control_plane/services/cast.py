"""解说席（Cast Seat）——平台侧只做「喂情报 / 收文字 / 广播 / 限流 / 持久化」。

解说**不由平台生成**（不走 LLM）：解说席是一个 `kind=cast` 的只读座位，由外部
agent 认领，通过 HTTP 轮询拿公开情报、再用 HTTP 提交解说文字。平台只当传声筒，
绝不臆造文案、不碰隐藏信息。

本模块只放纯常量与文本清洗工具，无状态、无后台线程。
"""
from __future__ import annotations

# 同一座位两次发言的最小间隔（毫秒）：防止 agent 刷屏。
CAST_MIN_GAP_MS = 800
# 一局最多接受多少条解说（所有解说座共享一个上限）。
CAST_BUDGET_COUNT = 200
# 单条解说文本最大长度（字符）。
CAST_MAX_CHARS = 200
# 房间内 cast 环形缓冲上限（持久化时取其中内容）。
CAST_RING_MAX = 500


def sanitize_cast_text(raw: object) -> str:
    """清洗解说文本：转字符串、去首尾空白、把换行压成空格、截断到上限。"""
    text = str(raw or "").strip()
    text = " ".join(text.split())
    return text[:CAST_MAX_CHARS]
