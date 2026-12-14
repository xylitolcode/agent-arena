"""GC 自检：死房间该收的都收得掉，活房间一个别动。

`python selftest_live_gc.py`（在 control-plane/ 下）
"""
import sys
import time

from control_plane.models.db import init_db
from control_plane.services import live_gc, live_room, live_session

init_db()

SEATS = [
    {"seat_index": 0, "bot_name": "gomoku_random", "kind": "human"},
    {"seat_index": 1, "bot_name": "gomoku_random", "kind": "baseline"},
]


def mk_room(game="gomoku", seats=SEATS, owner=None):
    meta = live_session.create_session(game_slug=game, seat_a=seats[0]["bot_name"],
                                       seat_b=seats[1]["bot_name"], seats=[s["bot_name"] for s in seats])
    meta["seats"] = seats
    room = live_room.get_or_create(meta["session_id"], meta)
    room.agent_owner = owner
    return room


def age(room, attr, seconds):
    setattr(room, attr, getattr(room, attr) - seconds)


def main() -> None:
    # 1) 刚建的房间：留着
    fresh = mk_room()
    assert live_gc.verdict(fresh) is None, live_gc.verdict(fresh)

    # 2) 建了没人接入、超时：收
    idle = mk_room()
    age(idle, "created_at", live_gc.PENDING_TTL_S + 5)
    assert live_gc.verdict(idle) == "建了房间没人接入", live_gc.verdict(idle)

    # 3) 终局宽限期内留着，过了才收
    done = mk_room()
    done.done = True
    done.done_at = time.monotonic()
    assert live_gc.verdict(done) is None
    age(done, "done_at", live_gc.DONE_TTL_S + 5)
    assert live_gc.verdict(done) == "终局宽限期到", live_gc.verdict(done)

    # 4) agent 对局没人轮询：收（不然重连永远 409）
    agent_room = mk_room(owner="owner-x")
    age(agent_room, "last_seen", live_gc.AGENT_TTL_S + 5)
    assert live_gc.verdict(agent_room) == "agent 停止轮询", live_gc.verdict(agent_room)
    agent_room.touched()
    assert live_gc.verdict(agent_room) is None, "刚轮询过就不该收"
    age(agent_room, "last_seen", live_gc.AGENT_TTL_S + 5)   # 再放回掉线态给 sweep 收

    # 5) 网页对局没订阅者且冷了很久：收
    web = mk_room()
    age(web, "last_seen", live_gc.IDLE_TTL_S + 5)
    assert live_gc.verdict(web) == "无人观看", live_gc.verdict(web)

    # 6) sweep 真的把它们摘掉、活房间留下；abort 会把 finished 落库
    reaped = live_gc.sweep()
    reaped_ids = {sid for sid, _ in reaped}
    expect = {r.session_id for r in (idle, done, agent_room, web)}
    assert expect <= reaped_ids, f"该收的没收：{expect - reaped_ids}，实际 {reaped}"
    for room in (idle, done, agent_room, web):
        assert room.session_id in reaped_ids, "该收的没收"
        assert live_room.get_room(room.session_id) is None, "收完还挂在 _rooms 里"
        assert live_session.get_session(room.session_id)["status"] == "finished"
        assert room.done is True
    assert live_room.get_room(fresh.session_id) is fresh, "活房间被误收"
    assert fresh.session_id not in reaped_ids

    # 7) reap_owner 只收自己名下的
    a = mk_room(owner="owner-a")
    b = mk_room(owner="owner-b")
    age(a, "last_seen", live_gc.AGENT_TTL_S + 5)
    age(b, "last_seen", live_gc.AGENT_TTL_S + 5)
    live_gc.reap_owner("owner-a")
    assert live_room.get_room(a.session_id) is None
    assert live_room.get_room(b.session_id) is b
    live_room.drop_room(b.session_id)

    # 8) 人类座兜底上限存在（0 也会被默认值接管）
    assert live_room.DEFAULT_HUMAN_TURN_TIMEOUT_MS >= 30_000

    live_room.drop_room(fresh.session_id)
    print("OK: GC 判定/回收/按 owner 清理都对，活房间没被误伤")


if __name__ == "__main__":
    sys.exit(main())
