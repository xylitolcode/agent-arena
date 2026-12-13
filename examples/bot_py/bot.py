"""示例提交 Bot（模拟用户源码）。M3 编译沙箱输入样例。

实现 /bot/health /bot/reset /bot/act 三个端点的最小逻辑，
编译沙箱只把运行所需文件拷入产物，不整树复制源码。
"""


def handler(obs: dict, rng=None) -> dict:
    legal = obs.get("legal_actions", [])
    if not legal:
        return {"action": "STAY"}
    return {"action": legal[0]}
