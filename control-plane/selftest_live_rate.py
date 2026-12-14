"""在线通道限频自检：令牌桶语义 + 与离线提交额度互不干扰。

    python selftest_live_rate.py     # 在 control-plane 目录下跑

覆盖：
1. 滑动窗口仍按 60s/limit 计数，返回 remaining；
2. 令牌桶允许一次性花掉 capacity（一局快棋的连续请求），超了才 429；
3. bucket 隔离：`live` 桶的消耗不动离线桶（同 owner）；
4. RateLimited 带 retry_after_s，可回给客户端做退避。
"""
from __future__ import annotations

from control_plane.services import auth


def main() -> None:
    owner = "u_ratetest"

    # 1. 滑动窗口：limit=3，第 4 次抛
    auth._hits.clear()
    out = None
    for _ in range(3):
        out = auth.check_rate(owner, limit=3)
    assert out["used"] == 3 and out["remaining"] == 0 and out["limit"] == 3, out
    try:
        auth.check_rate(owner, limit=3)
        raise AssertionError("滑动窗口没挡住超限")
    except auth.RateLimited as e:
        assert e.retry_after_s > 0

    # 2. 令牌桶：capacity=5，狂打 5 次通过，第 6 次 429
    auth._tokens.clear()
    for _ in range(5):
        auth.check_burst(owner, capacity=5, refill_per_min=60, bucket="live")
    try:
        auth.check_burst(owner, capacity=5, refill_per_min=60, bucket="live")
        raise AssertionError("令牌桶没挡住超限")
    except auth.RateLimited as e:
        assert e.retry_after_s >= 1, e.retry_after_s

    # 3. 桶隔离：live 桶耗尽后，离线桶（无 bucket）照样能过
    auth._hits.clear()
    auth.check_rate(owner, limit=3)
    # 4. 补满后恢复：把 last 时间往前拨，模拟时间流逝
    key = f"burst:live:{owner}"
    tokens, _last = auth._tokens[key]
    auth._tokens[key] = (tokens, 0.0)
    got = auth.check_burst(owner, capacity=5, refill_per_min=60, bucket="live")
    assert got["capacity"] == 5

    # 5. live 与 offline 的 key 前缀不同（互不污染）
    auth._hits.clear()
    auth.check_rate(owner, limit=2, bucket="live")
    auth.check_rate(owner, limit=2)          # 离线桶第一次，没被 live 消耗
    assert any(k.startswith("live:") for k in auth._hits) and owner in auth._hits

    print("OK: 滑动窗口/令牌桶/桶隔离/退避时间都对")


if __name__ == "__main__":
    main()
