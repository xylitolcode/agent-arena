"""T7-1 自检：提交源码进程内构建，built/failed 落库，list/get/handler。

`uv run python selftest_agent_bot.py`（在 control-plane/ 下）
"""
from control_plane.models.db import init_db
from control_plane.services import agent_bot

init_db()

GOOD = (
    "def handler(obs, rng=None):\n"
    "    legal = obs['legal_actions']\n"
    "    return {'action': legal[0]}\n"
)
BAD = "def not_a_handler(): pass\n"


def main() -> None:
    ok = agent_bot.submit_bot("grid-forage", "greedy", GOOD)
    assert ok["build_status"] == "built", ok
    assert agent_bot.get_handler(ok["bot_id"]) is not None

    bad = agent_bot.submit_bot("grid-forage", "broken", BAD)
    assert bad["build_status"] == "failed"
    assert "handler" in bad["build_log"]

    # 未知游戏 400 级
    try:
        agent_bot.submit_bot("no-game", "x", GOOD)
        raise AssertionError("应抛 ValueError")
    except ValueError:
        pass

    rows = agent_bot.list_bots()
    assert any(r["bot_id"] == ok["bot_id"] for r in rows)
    got = agent_bot.get_bot(ok["bot_id"])
    assert got["name"] == "greedy"

    # handler 可调用并回合法动作
    h = agent_bot.get_handler(ok["bot_id"])
    out = h({"legal_actions": ["E", "W"]})
    assert out == {"action": "E"}, out

    print("built:", ok["bot_id"], "failed:", bad["bot_id"])
    print("OK: 源码提交构建 built/failed，list/get/handler 可用")


if __name__ == "__main__":
    main()
