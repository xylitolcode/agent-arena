"""对外输出时间的统一口径。

库里所有 `created_at` / `finished_at` 都是 **UTC 的无时区 datetime**（`datetime.now(timezone.utc)`
再去掉 tzinfo）。之前直接 `.isoformat()` 吐给前端：字符串不带时区，浏览器按“本地时间”解释，
于是中国区看到的时间整整早 8 小时（榜上 12:04，墙上 20:04）。

修法：所有对外时间统一过 `iso_local()`，带上明确偏移（默认 +08:00）。
好处是字符串前 16 位仍是人眼能读的本地墙钟（前端 `slice(0,16)` 不用改），
同时 `new Date(s)` 也能算出正确的时间戳。

偏移用固定值而不是 zoneinfo：slim 镜像里不一定有 tzdata，固定偏移不依赖系统数据。
中国无夏令时，够用；换地区改环境变量 `ARENA_DISPLAY_UTC_OFFSET` 即可。
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

_OFFSET_H = float(os.environ.get("ARENA_DISPLAY_UTC_OFFSET", "8"))
DISPLAY_TZ = timezone(timedelta(hours=_OFFSET_H))


def iso_local(dt: datetime | None) -> str | None:
    """UTC（或无时区）datetime → 带偏移的 ISO 字符串；None 原样返回 None。"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(DISPLAY_TZ).isoformat()
