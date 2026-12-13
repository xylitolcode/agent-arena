"""T2-2 自检：Bot 客户端握手与异常分类。`uv run python selftest_botclient.py`。"""
from arena_runner import InProcessBotClient, is_legal


def good_handler(obs: dict, rng=None) -> dict:
    legal = obs["legal_actions"]
    return {"action": legal[0]}


def boom_handler(obs: dict, rng=None) -> dict:
    raise RuntimeError("bot exploded")


def main() -> None:
    obs = {
        "tick": 3,
        "you": {"seat": 0, "pos": [0, 0], "score": 0},
        "visible": {},
        "legal_actions": ["N", "E", "STAY"],
        "deadline_ms": 50,
    }

    # 正常握手
    ok = InProcessBotClient(good_handler)
    ok.reset(seed=42, seat=0)
    reply = ok.act(obs, deadline_ms=50)
    assert reply.status == "ok", reply
    assert reply.action == {"action": "N"}, reply.action
    assert ok.health() is True

    # 崩溃分类：异常 → crash，不抛出
    bad = InProcessBotClient(boom_handler)
    crash = bad.act(obs, deadline_ms=50)
    assert crash.status == "crash" and crash.action is None, crash

    # 合法性校验：在集内 ok，不在集内 / None 判 illegal
    assert is_legal({"action": "E"}, ["N", "E", "STAY"])
    assert not is_legal({"action": "ATTACK"}, ["N", "E", "STAY"])
    assert not is_legal(None, ["N", "E", "STAY"])

    print("good:", reply.action, "| crash:", crash.status, "| legal 校验通过")
    print("OK: 握手正常，崩溃/非法分类正确，主循环不被拖死")


if __name__ == "__main__":
    main()
