"""T6-2 自检：扫描非法率越阈落 flag，复核列表过滤，POST 处置翻转。

`uv run python selftest_anticheat_api.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.services import anticheat

init_db()
client = TestClient(app)


def _fake_turns() -> list[dict]:
    # seat1 三次动作两次 illegal -> 触发 illegal_action 与 illegal_rate
    return [
        {"actions": [{"seat": 0, "status": "ok", "action": {"action": "E"}},
                     {"seat": 1, "status": "illegal", "action": None}]},
        {"actions": [{"seat": 0, "status": "ok", "action": {"action": "E"}},
                     {"seat": 1, "status": "illegal", "action": None}]},
        {"actions": [{"seat": 0, "status": "ok", "action": {"action": "STAY"}},
                     {"seat": 1, "status": "ok", "action": {"action": "W"}}]},
    ]


def main() -> None:
    flags = anticheat.scan_records("af_api_01", _fake_turns())
    assert flags, "应产生 flag"
    fid = flags[0]["id"]
    reasons = {f["reason"] for f in flags}
    assert "illegal_action" in reasons

    r = client.get("/api/anticheat/flags", params={"status": "pending"})
    assert r.status_code == 200, r.text
    assert any(f["id"] == fid for f in r.json()["flags"])

    # 处置 confirm
    res = client.post(f"/api/anticheat/flags/{fid}/resolve", json={"status": "confirmed"})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "confirmed"

    # 非法状态 400，不存在 404
    bad = client.post("/api/anticheat/flags/999999/resolve", json={"status": "junk"})
    assert bad.status_code == 400, bad.status_code
    miss = client.post("/api/anticheat/flags/999999/resolve", json={"status": "cleared"})
    assert miss.status_code == 404, miss.status_code

    print("flags:", [(f["reason"], f["status"]) for f in flags])
    print("OK: 扫描越阈落 flag，列表过滤，POST 处置翻转，400/404 正确")


if __name__ == "__main__":
    main()
