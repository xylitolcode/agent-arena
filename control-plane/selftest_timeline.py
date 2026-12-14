"""T19-6 自检：agent 只在轮到它时被叫醒，一次拿回「上次出招之后发生了什么」的时间线。

不测 HTTP，直接驱动 LiveRoom（少绕两层，断言更准）：
- agent 座位每 tick 都能推进，但只有轮到它时 wait_for_turn 才醒；
- snapshot(since=上次 version) 返回 timeline，事件按 tick 归位；
- 连续无事件的 tick 折叠成 `ticks a-b: no events`；
- 时间线有上限，超出用 timeline_omitted 记账，不会把上下文塞爆。

`python selftest_timeline.py`（在 control-plane/ 下）
"""
import asyncio

from control_plane.models.db import init_db
from control_plane.services import live_room, live_session


def _make_room():
    """建一条真实 DB 会话再包成房间：LiveRoom 的 _run 会回写 session 状态。"""
    meta = live_session.create_session(
        game_slug="grid-forage",
        seats=["human", {"name": "tier0_random"}],
        tick_rate_ms=20,
    )
    return live_room.LiveRoom(meta["session_id"], meta)


async def main() -> None:
    init_db()

    # ---- 1) 只有轮到 agent 时才醒；醒来能拿到完整时间线
    room = _make_room()
    room.driver.start()
    task = asyncio.create_task(room._run())
    try:
        since = 0
        timeline_events = 0
        timeline_acts = 0
        turns = 0
        deadline = asyncio.get_event_loop().time() + 15
        while turns < 4 and asyncio.get_event_loop().time() < deadline:
            await room.wait_for_turn(0, timeout_s=2.0)
            if room.done:
                break
            if room.driver.awaiting != 0:
                continue          # 超时返回：没轮到它就不该有 timeline/决策
            snap = room.snapshot(0, since=since)
            assert snap["awaiting_you"] is True
            assert "timeline" in snap and "timeline_omitted" in snap
            for entry in snap["timeline"]:
                assert "tick" in entry, entry
                assert entry.get("events") or entry.get("acts"), f"空条目不该出现: {entry}"
                timeline_events += len(entry.get("events") or [])
                timeline_acts += len(entry.get("acts") or [])
            since = snap["version"]
            turns += 1
            room.submit(0, snap["legal_actions"][0])
            await asyncio.sleep(0.05)
        assert turns >= 3, f"只轮到 {turns} 次，驱动可能没在跑"
        assert timeline_events + timeline_acts >= 1, "时间线里一条事件/动作都没有，说明没记历史"
        print(f"  ok   只在轮到时醒  turns={turns} 事件={timeline_events} 动作={timeline_acts}")

        # ---- 2) 静默 tick 折叠：自己走一步、对手也走一步，中间应该出现合并记录或短时间线
        snap = room.snapshot(0, since=since)
        assert snap["since"] == since
        assert isinstance(snap["timeline"], list)
        assert len(snap["timeline"]) <= live_room.TIMELINE_MAX
        print(f"  ok   增量快照  version={snap['version']} 条目={len(snap['timeline'])}")

        # ---- 3) 时间线有上限：塞 200 条后只回 TIMELINE_MAX 条，且 omitted 记账
        room._history.clear()
        for v in range(1, 201):
            room._history.append({"version": v, "tick": v, "events": [f"ev{v}"]})
        snap = room.snapshot(0, since=0)
        assert len(snap["timeline"]) == live_room.TIMELINE_MAX, len(snap["timeline"])
        assert snap["timeline_omitted"] == 200 - live_room.TIMELINE_MAX
        assert snap["timeline"][-1]["events"] == ["ev200"], "时间线要保留最新的，别只留最旧的"
        print(f"  ok   时间线上限  {len(snap['timeline'])} 条 + omitted={snap['timeline_omitted']}")

        # ---- 4) 静默折叠：连续 8 个无事件 tick 合成一条
        room._history.clear()
        for v in range(1, 9):
            room._history.append({"version": v, "tick": v, "events": []})
        room._history.append({"version": 9, "tick": 9, "events": ["seat0 plays N"]})
        tl = room.snapshot(0, since=0)["timeline"]
        joined = [e for e in tl if any("no events" in str(x) for x in e["events"])]
        assert joined, f"静默 tick 没被折叠：{tl}"
        print(f"  ok   静默折叠  {joined[0]['events'][0]}")
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    print("ALL GREEN")


if __name__ == "__main__":
    asyncio.run(main())
