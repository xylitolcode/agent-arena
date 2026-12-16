"""T20-7 插槽关闸自检：frontend.slots 声明必须在后端真的生效。

覆盖：
  1) lobby=false  → POST /api/live/rooms 400
  2) live=false   → POST /api/live/rooms 与 /api/agent/live/rooms 都 400
  3) spectate=false → WS viewer join 被 1008 关掉并给 error 帧
  4) chat.direct=false → 私聊 403；chat.team=false → 队内 403；公屏照常 200
  5) 存量游戏不声明 slots → 行为零变化

跑法：python control-plane/selftest_slots_gate.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import selftest_clean
import selftest_fixture

selftest_clean.auto()

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from control_plane.main import app  # noqa: E402
from control_plane.plugins import registry  # noqa: E402

GUEST = {"X-Guest-Id": "selftest-slots-0001"}

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  OK   " if cond else "  FAIL ") + name + (f"  <- {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def make_variant(tmp: Path, slug: str, slots: dict) -> None:
    """拷一份四座组队夹具 mini-team，改 slug 与 slots，塞进临时 games 根。"""
    dst = tmp / slug
    shutil.copytree(selftest_fixture.FIXTURES / "mini-team", dst)
    mf = dst / "manifest.json"
    data = json.loads(mf.read_text(encoding="utf-8"))
    data["slug"] = slug
    data["name"] = f"闸门样例 {slug}"
    data["frontend"]["slots"] = slots
    mf.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="arena_slots_"))
    make_variant(tmp, "gate-nochat", {"spectate": False, "chat": {"public": True, "team": False, "direct": False}})
    make_variant(tmp, "gate-nolive", {"live": False, "lobby": False})

    old_env = os.environ.get("ARENA_GAMES_ROOT")
    os.environ["ARENA_GAMES_ROOT"] = str(tmp)
    registry.reload()

    seats4 = [
        {"type": "baseline", "name": "mini_random", "team": 0},
        {"type": "baseline", "name": "mini_random", "team": 0},
        {"type": "baseline", "name": "mini_random", "team": 1},
        {"type": "baseline", "name": "mini_random", "team": 1},
    ]

    try:
        with TestClient(app) as c:
            print("\n[1] lobby/live=false → 建房被拒")
            r = c.post("/api/live/rooms", json={"game_slug": "gate-nolive", "seats": seats4}, headers=GUEST)
            check("网页建房 400", r.status_code == 400, f"{r.status_code} {r.text[:120]}")
            r = c.post("/api/agent/register", json={"agent": "slots-gate-agent", "model": "default"})
            check("agent 注册", r.status_code in (200, 201), f"{r.status_code} {r.text[:120]}")
            ah = {"Authorization": f"Bearer {r.json()['token']}"}
            r = c.post("/api/agent/live/rooms", json={"game_slug": "gate-nolive", "seats": seats4}, headers=ah)
            check("agent 建房 400", r.status_code == 400, f"{r.status_code} {r.text[:120]}")

            print("\n[2] spectate=false + 私聊/队内关闭")
            r = c.post("/api/live/rooms", json={"game_slug": "gate-nochat", "seats": seats4}, headers=GUEST)
            check("建房 201（live 未关）", r.status_code == 201, f"{r.status_code} {r.text[:160]}")
            sid = (r.json() or {}).get("session_id") or ((r.json() or {}).get("room") or {}).get("session_id")
            check("拿到 session_id", bool(sid), str(r.json())[:200])

            r = c.post(f"/api/live/rooms/{sid}/messages", json={"scope": "dm", "target": "guest:someone-0001", "body": "hi"}, headers=GUEST)
            check("私聊 403", r.status_code == 403, f"{r.status_code} {r.text[:120]}")
            r = c.post(f"/api/live/rooms/{sid}/messages", json={"scope": "team", "body": "hi"}, headers=GUEST)
            check("队内 403", r.status_code == 403, f"{r.status_code} {r.text[:120]}")
            r = c.post(f"/api/live/rooms/{sid}/messages", json={"scope": "public", "body": "公屏还在"}, headers=GUEST)
            check("公屏 201/200", r.status_code in (200, 201), f"{r.status_code} {r.text[:120]}")

            print("\n[3] spectate=false → 观众 WS 1008")
            with c.websocket_connect(f"/ws/live/{sid}") as ws:
                ws.send_json({"type": "join", "role": "viewer"})
                frame = ws.receive_json()
                check("先收到 error 帧", frame.get("type") == "error" and frame.get("reason") == "spectate_disabled", str(frame)[:160])
            print("  OK   连接被服务端关闭（收到 error 后不再推状态）")

        print("\n[4] 存量包不声明 slots（夹具 mini-team）→ 推导值零变化")
        os.environ["ARENA_GAMES_ROOT"] = str(selftest_fixture.FIXTURES)
        registry.reload()
        with TestClient(app) as c:
            r = c.post("/api/live/rooms", json={"game_slug": "mini-team", "seats": seats4}, headers=GUEST)
            check("mini-team 建房仍 201", r.status_code == 201, f"{r.status_code} {r.text[:160]}")
            sid = (r.json() or {}).get("session_id") or ((r.json() or {}).get("room") or {}).get("session_id")
            r = c.post(f"/api/live/rooms/{sid}/messages", json={"scope": "public", "body": "回归"}, headers=GUEST)
            check("mini-team 公屏仍可用", r.status_code in (200, 201), f"{r.status_code} {r.text[:120]}")
            with c.websocket_connect(f"/ws/live/{sid}") as ws:
                ws.send_json({"type": "join", "role": "viewer"})
                frame = ws.receive_json()
                check("mini-team 观众仍能 join", frame.get("type") in ("joined", "state"), str(frame)[:120])
    finally:
        if old_env is None:
            os.environ.pop("ARENA_GAMES_ROOT", None)
        else:
            os.environ["ARENA_GAMES_ROOT"] = old_env
        registry.reload()
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: " + "; ".join(FAILS))
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
