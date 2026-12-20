"""解说席（Cast Seat）自检。

设计口径（见 docs/designs/cast-and-referee-v1.md §2 与后续 pivot）：
解说席是 **agent 认领的只读座**——平台不生成文本、不碰 LLM，只做「公开情报下发 +
发言传声 + 落盘」。外部 agent 自己轮询 GET /cast 拿公开视图、自己 POST /cast 发话。

跑法：control-plane/ 下 `uv run python selftest_cast.py`

覆盖：
1. 座位模型：cast 座不进 max_players、不进 driver，房间能正常结束；
2. 复现性：同种子「含 cast」与「不含 cast」两局 turns[*].hash 完全一致；
   replay 顶层有 casts，且 casts 不在任何 turn 里（不污染回合 hash）；
3. 纯单元：sanitize_cast_text / Room.can_cast（min-gap、条数预算）；
4. HTTP 鉴权/槽位：cast 座 POST 动作 403、非 cast 座 POST 解说 403、
   槽位关 → GET /casts 404 / 建房 400、空解说 400、非主人 403；
5. 真对局里 agent 发过解说 → 结束后 GET /cast 200（公开视图无隐藏键）、
   GET /casts 读得到、落盘 matches/{sid}.json 有 casts。
"""
from __future__ import annotations

import asyncio
import json
import os
import time

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.plugins import registry
from control_plane.services import auth, live_room, live_session
from control_plane.services import cast as cast_mod

FAIL: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


# -- 驱动一局真对局（在独立事件循环里跑完） ----------------------------------

def _run_game(seats: list, seed: int, cast_posts: list[str] | None = None) -> dict:
    async def inner() -> dict:
        body = live_session.create_session(
            game_slug="gomoku", seats=seats, seed=seed, tick_rate_ms=20,
        )
        sid = body["session_id"]
        room = live_room.get_or_create(sid, body, autostart=True)
        cast_idx = next((s["seat_index"] for s in body["seats"] if s["kind"] == "cast"), None)
        mid: dict = {}
        while not room.done:
            await asyncio.sleep(0.01)
            # 跑到有点内容、还没发过解说时，模拟 agent 拉一次情报并发言
            if cast_idx is not None and not mid and len(room._history) >= 3:
                mid["intel"] = room.cast_intel(cast_idx)
                frames = []
                for t in (cast_posts or []):
                    frames.append(room.emit_cast(
                        {"text": t, "by": "解说", "seat_index": cast_idx}))
                mid["frames"] = frames
        return {"sid": sid, "max_players": body["max_players"],
                "cast_idx": cast_idx, "mid": mid, "room": room}
    return asyncio.run(inner())


def _read_replay(sid: str) -> dict:
    path = os.path.join(live_room.MATCH_DIR, f"{sid}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    registry.reload()
    init_db()
    client = TestClient(app)

    # 一个真实 agent 身份（用来充当解说座主人）
    reg = auth.register(agent="cast-selftest", model="m1")
    token, owner = reg["token"], reg["owner_id"]
    H = {"Authorization": f"Bearer {token}"}

    print("[1] 座位模型：cast 不进 max_players / 不进 driver，房间能结束")
    with_cast = _run_game(
        seats=[{"type": "baseline", "name": "gomoku_random"},
               {"type": "baseline", "name": "gomoku_greedy"},
               {"kind": "cast", "name": "解说", "owner_id": owner}],
        seed=7, cast_posts=["白方落子中腹，气势不错。"],
    )
    check("max_players 只数玩家（=2）", with_cast["max_players"] == 2, str(with_cast["max_players"]))
    check("driver 只跑玩家（n_seats=2）", with_cast["room"].driver.n_seats == 2,
          str(with_cast["room"].driver.n_seats))
    check("房间正常结束", with_cast["room"].done is True)
    check("cast_idx 在末尾（=2）", with_cast["cast_idx"] == 2, str(with_cast["cast_idx"]))
    check("解说座登记进 watcher_seats", len(with_cast["room"].watcher_seats) == 1)

    print("[2] 复现性：含 cast vs 不含 cast 的 turns[*].hash 一致")
    no_cast = _run_game(
        seats=[{"type": "baseline", "name": "gomoku_random"},
               {"type": "baseline", "name": "gomoku_greedy"}],
        seed=7,
    )
    rp_cast = _read_replay(with_cast["sid"])
    rp_plain = _read_replay(no_cast["sid"])
    h_cast = [t.get("hash") for t in rp_cast["turns"]]
    h_plain = [t.get("hash") for t in rp_plain["turns"]]
    check("回合数一致", len(h_cast) == len(h_plain), f"{len(h_cast)} vs {len(h_plain)}")
    check("逐回合 hash 一致", h_cast == h_plain)
    check("replay 顶层有 casts", isinstance(rp_cast.get("casts"), list))
    check("casts 不在任何 turn 里", all("casts" not in t for t in rp_cast["turns"]))
    check("真对局里发过解说（casts 非空）", len(rp_cast.get("casts") or []) >= 1,
          str(len(rp_cast.get("casts") or [])))

    print("[3] 纯单元：sanitize_cast_text / can_cast")
    check("去首尾空白并折叠内部空白", cast_mod.sanitize_cast_text("  a   b  ") == "a b")
    check("超长截断到 CAST_MAX_CHARS",
          len(cast_mod.sanitize_cast_text("x" * 500)) == cast_mod.CAST_MAX_CHARS)
    check("纯空白 → 空串", cast_mod.sanitize_cast_text("   \n\t ") == "")
    check("None → 空串", cast_mod.sanitize_cast_text(None) == "")

    body_u = live_session.create_session(
        game_slug="gomoku",
        seats=[{"type": "baseline", "name": "gomoku_random"},
               {"type": "baseline", "name": "gomoku_random"}],
        seed=3,
    )
    uroom = live_room.get_or_create(body_u["session_id"], body_u, autostart=False)
    ok, _ = uroom.can_cast(9)
    check("首条放行", ok is True)
    uroom.emit_cast({"text": "hi", "by": "t", "seat_index": 9})
    ok2, code2 = uroom.can_cast(9)
    check("同座立刻再发 → too_fast", (ok2 is False and code2 == "too_fast"), code2)
    uroom._cast_last_ms[9] -= 100000          # 假装过了很久
    ok3, _ = uroom.can_cast(9)
    check("间隔够 → 放行", ok3 is True)
    uroom.cast_count = cast_mod.CAST_BUDGET_COUNT
    okb, codeb = uroom.can_cast(8)
    check("超条数预算 → over_budget", (okb is False and codeb == "over_budget"), codeb)

    print("[4] HTTP 鉴权 / 槽位门禁（不依赖运行中房间）")
    # 4a 槽位关 → 建房 400（grid-forage 未声明 cast）
    r = client.post("/api/live/rooms", headers={"X-Guest-Id": "guest_abcdef"},
                    json={"game_slug": "grid-forage",
                          "seats": [{"type": "baseline", "name": "tier0_random"},
                                    {"type": "baseline", "name": "tier1_rule"},
                                    {"kind": "cast", "name": "解说"}]})
    check("建房含 cast 但槽位关 → 400", r.status_code == 400, str(r.status_code))

    # 4b 槽位关 → GET /casts 404（先用普通两座建一个 grid-forage 会话）
    r = client.post("/api/live/sessions",
                    json={"game_slug": "grid-forage", "seat_a": "tier1_rule",
                          "seat_b": "tier0_random"})
    sid_off = r.json()["session_id"]
    r = client.get(f"/api/live/rooms/{sid_off}/casts")
    check("槽位关 → GET /casts 404", r.status_code == 404, str(r.status_code))

    # 4c 非 cast 座 POST 解说 → 403
    r = client.post("/api/live/sessions",
                    json={"game_slug": "gomoku",
                          "seats": [{"type": "baseline", "name": "gomoku_random"},
                                    {"type": "baseline", "name": "gomoku_greedy"},
                                    {"kind": "cast", "name": "解说", "owner_id": owner}]})
    sid_g = r.json()["session_id"]
    r = client.post(f"/api/live/rooms/{sid_g}/seats/0/cast", headers=H, json={"text": "hi"})
    check("非 cast 座 POST 解说 → 403", r.status_code == 403, str(r.status_code))

    # 4d cast 座但槽位关 → 404（grid-forage 会话里放一个 cast 座）
    r = client.post("/api/live/sessions",
                    json={"game_slug": "grid-forage",
                          "seats": [{"type": "baseline", "name": "tier0_random"},
                                    {"type": "baseline", "name": "tier1_rule"},
                                    {"kind": "cast", "name": "解说", "owner_id": owner}]})
    sid_gf = r.json()["session_id"]
    r = client.post(f"/api/live/rooms/{sid_gf}/seats/2/cast", headers=H, json={"text": "hi"})
    check("cast 座但槽位关 → POST 404", r.status_code == 404, str(r.status_code))

    # 4e 非主人 POST 解说 → 403（cast 座主人设成别人）
    r = client.post("/api/live/sessions",
                    json={"game_slug": "gomoku",
                          "seats": [{"type": "baseline", "name": "gomoku_random"},
                                    {"type": "baseline", "name": "gomoku_greedy"},
                                    {"kind": "cast", "name": "解说", "owner_id": "u_notme"}]})
    sid_nm = r.json()["session_id"]
    r = client.post(f"/api/live/rooms/{sid_nm}/seats/2/cast", headers=H, json={"text": "hi"})
    check("非主人 POST 解说 → 403", r.status_code == 403, str(r.status_code))

    # 4f cast 座 POST 动作（arena 端点）→ 403
    r = client.post(f"/api/agent/live/rooms/{sid_g}/seats/2/actions",
                    headers=H, json={"action": "{}", "iters": 0})
    check("cast 座 POST 动作 → 403", r.status_code == 403, str(r.status_code))

    print("[5] 真对局结束后：GET /cast 200（公开视图无隐藏键）、GET /casts 读得到")
    gsid = with_cast["sid"]
    cidx = with_cast["cast_idx"]
    r = client.get(f"/api/live/rooms/{gsid}/seats/{cidx}/cast", headers=H)
    check("主人 GET 情报 200", r.status_code == 200, str(r.status_code))
    intel = r.json()
    check("role=cast", intel.get("role") == "cast")
    sv = intel.get("spectator_view") or {}
    check("spectator_view 是公开视图（dict）", isinstance(sv, dict))
    hidden = {"private", "deck", "deck_pos", "holes", "all_holes"}
    check("公开视图无隐藏键", not (hidden & set(sv.keys())), str(hidden & set(sv.keys())))
    check("mode=replay（已结束）", intel.get("mode") == "replay", intel.get("mode"))

    r = client.get(f"/api/live/rooms/{gsid}/casts?since=0")
    check("GET /casts 200", r.status_code == 200, str(r.status_code))
    cj = r.json()
    check("casts 非空", len(cj.get("casts") or []) >= 1, str(len(cj.get("casts") or [])))
    check("有递增 seq", cj.get("seq", 0) >= 1, str(cj.get("seq")))

    # 非主人 GET 情报 → 403
    reg2 = auth.register(agent="cast-selftest-2", model="m2")
    H2 = {"Authorization": f"Bearer {reg2['token']}"}
    r = client.get(f"/api/live/rooms/{gsid}/seats/{cidx}/cast", headers=H2)
    check("非主人 GET 情报 → 403", r.status_code == 403, str(r.status_code))

    print("[6] 增量情报（省 token）：since 游标 / 无更新极简 / 默认不含整盘视图")
    base = client.get(f"/api/live/rooms/{gsid}/seats/{cidx}/cast", headers=H).json()
    v = base.get("version")
    check("首次全量带 state_digest", isinstance(base.get("state_digest"), dict)
          and "version" in base["state_digest"])
    check("首次全量 changed=True", base.get("changed") is True)
    # 无更新 → 极简
    same = client.get(f"/api/live/rooms/{gsid}/seats/{cidx}/cast?since={v}", headers=H).json()
    check("since=当前 version → changed=False", same.get("changed") is False)
    check("since=当前 version → events 为空", same.get("events") == [])
    check("无更新返回不含 spectator_view", "spectator_view" not in same)
    # 增量从 0 → 有事件，但默认不带整盘视图；full=1 才带
    inc = client.get(f"/api/live/rooms/{gsid}/seats/{cidx}/cast?since=0", headers=H).json()
    check("since=0 → changed=True", inc.get("changed") is True)
    check("since=0 → 有增量事件", len(inc.get("events") or []) >= 1, str(len(inc.get("events") or [])))
    check("增量默认不带 spectator_view", "spectator_view" not in inc)
    check("增量带 state_digest", isinstance(inc.get("state_digest"), dict))
    inc_full = client.get(f"/api/live/rooms/{gsid}/seats/{cidx}/cast?since=0&full=1", headers=H).json()
    check("full=1 → 才带 spectator_view", isinstance(inc_full.get("spectator_view"), dict))

    print()
    if FAIL:
        print("FAILED:", ", ".join(FAIL))
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
