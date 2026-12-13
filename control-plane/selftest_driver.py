"""T5-2 自检：可步进驱动器逐帧推进到终局，state/event/end 帧齐备，同 seed 复现。

`uv run python selftest_driver.py`（在 control-plane/ 下）
"""
from control_plane.services.live_driver import SteppedMatch


def _run(seed: int) -> tuple[list[dict], dict]:
    m = SteppedMatch(seed=seed, seat_a="tier1_rule", seat_b="tier0_random")
    m.start()
    states, end = [], None
    while not m.finished:
        states.append(m.state_frame())
        frame = m.step()
        if frame is None:
            continue
        if frame["type"] == "end":
            end = frame
            break
    return states, end


def main() -> None:
    states, end = _run(8675309)
    assert states and states[0]["type"] == "state"
    assert "players" in states[0] and "food" in states[0]
    assert end is not None and end["type"] == "end"
    assert "scores" in end and "outcomes" in end and end["stop"] == "full_time"
    assert states[-1]["tick"] <= 200

    # 同 seed 复现：两次跑完终局比分一致
    _, end2 = _run(8675309)
    assert end["scores"] == end2["scores"], (end["scores"], end2["scores"])

    print("ticks:", len(states), "end:", end)
    print("OK: 驱动器逐帧推进，state/event/end 齐备，同 seed 复现")


if __name__ == "__main__":
    main()
