"""T4-2 自检：回放落盘索引写入与按 match_id 查询。

`uv run python selftest_replay.py`（在 control-plane/ 下）
"""
from control_plane.models.db import init_db
from control_plane.services.replay_store import get_replay, record_replay


def main() -> None:
    init_db()

    replay = {
        "format": "arena-replay", "version": 1, "seed": 8675309,
        "turns": [
            {"t": 0, "obs": [], "actions": [], "events": [], "hash": "aaaa000000000001"},
            {"t": 1, "obs": [], "actions": [], "events": [], "hash": "bbbb000000000002"},
        ],
        "results": {"scores": [14, 2], "stop": {"rule": "full_time", "turn": 2}},
    }

    rec = record_replay("selftest_match_01", 8675309, replay, "matches/selftest_match_01.json")
    print("recorded:", rec)
    assert rec["hash_val"] == "bbbb000000000002", "应取末回合 hash"
    assert rec["turns"] == 2

    got = get_replay("selftest_match_01")
    assert got is not None, "按 match_id 应查到元数据"
    assert got["seed"] == 8675309
    assert got["object_key"] == "matches/selftest_match_01.json"
    assert got["scores"] == "[14, 2]"

    assert get_replay("no_such_match") is None
    print("fetched:", {k: got[k] for k in ("match_id", "seed", "hash_val", "turns")})
    print("OK: 回放索引写入，按 match_id 可查元数据")


if __name__ == "__main__":
    main()
