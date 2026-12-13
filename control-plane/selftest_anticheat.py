"""T6-1 自检：AnticheatFlag 落库、列表、处置状态翻转。

`uv run python selftest_anticheat.py`（在 control-plane/ 下）
"""
from control_plane.models.db import init_db
from control_plane.services import anticheat

init_db()


def main() -> None:
    f = anticheat.raise_flag(
        match_id="af_self_01", seat=1, reason="illegal_rate",
        detail="非法动作率越阈", evidence={"illegal": 3, "total": 10, "rate": 0.3},
    )
    assert f["status"] == "pending" and f["evidence"]["illegal"] == 3

    rows = anticheat.list_flags()
    assert any(r["id"] == f["id"] for r in rows)

    pending = anticheat.list_flags(status="pending")
    assert any(r["id"] == f["id"] for r in pending)

    done = anticheat.resolve(f["id"], "confirmed")
    assert done["status"] == "confirmed" and done["resolved_at"] is not None

    cleared = anticheat.resolve(anticheat.raise_flag(
        "af_self_02", 0, "illegal_action", "单次非法动作", {}
    )["id"], "cleared")
    assert cleared["status"] == "cleared"

    print("flag:", f["id"], f["reason"], "->", done["status"])
    print("OK: flag 落库/列表/处置翻转持久化")


if __name__ == "__main__":
    main()
