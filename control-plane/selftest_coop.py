"""合作局（dual-torch）自检：manifest.coop、结算同胜同负、天梯不互算、实时驱动、大厅补位。

跑法：control-plane/.venv/Scripts/python.exe selftest_coop.py

覆盖：
1. manifest coop 校验（与 teams 互斥；必须固定同桌且 ≥2 座）；dual-torch 清单加载成功
2. runner：coop 局全座同胜负、两座同分、replay 带 coop/outcome、不进 team 口径
3. 实时驱动 SteppedMatch：end 帧带 coop/team_outcome、outcomes 一致、winner 留空、replay 一致
4. agent_match：coop 局落库不写 rating / winner_seat，不入 ELO
5. live_session.fill_open_seats：空座补内置基线，已认领/已 ready 的不动，档位要存在
"""
from __future__ import annotations

import sys

import selftest_clean  # noqa: E402  自测收尸

from arena_runner import InProcessBotClient, Seat, rank_outcomes, run_match
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.ladder import Ladder, LadderEntry
from control_plane.plugins import registry
from control_plane.plugins.kernel_loader import load_game
from control_plane.plugins.manifest import (
    BackendDecl, FrontendDecl, GameManifest, Players, TeamsDecl,
)
from control_plane.services import agent_match, live_session
from control_plane.services import ladder as ladder_svc
from control_plane.services.live_driver import SteppedMatch

import importlib.util
from pathlib import Path

FAIL: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


def _load_dual_bots():
    path = Path(__file__).resolve().parent.parent / "games" / "dual-torch" / "bots.py"
    spec = importlib.util.spec_from_file_location("dual_torch_bots", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _seat(name: str, handler, team=None) -> Seat:
    return Seat(InProcessBotClient(handler), name=name, team=team)


def _mk_manifest(**backend_kw):
    return GameManifest(
        slug="coop-probe", name="合作探针",
        backend=BackendDecl(
            difficulty_stars=1, time_limit_s=120, kernel="x:Y",
            challenger_prompt="challenger-prompt.md", **backend_kw,
        ),
        frontend=FrontendDecl(board="cells"),
    )


def main() -> int:
    registry.reload()
    init_db()
    selftest_clean.auto()
    bots = _load_dual_bots()

    print("[1] manifest coop 声明")
    m = registry.get_manifest("dual-torch")
    check("dual-torch 清单加载成功", m is not None)
    check("dual-torch 是 coop 局", bool(m and m.backend.coop))
    check("coop 局不声明 teams", m is not None and m.backend.teams is None)
    ok = _mk_manifest(players=Players(min=2, max=2), coop=True)
    check("coop 2 座合法", ok.backend.coop is True)
    for label, kw in (
        ("coop 与 teams 互斥", dict(players=Players(min=4, max=4), coop=True,
                                   teams=TeamsDecl(count=2, size=2))),
        ("coop 不能非固定桌", dict(players=Players(min=1, max=2), coop=True)),
        ("coop 不能单座", dict(players=Players(min=1, max=1), coop=True)),
    ):
        try:
            _mk_manifest(**kw)
            check(label, False)
        except Exception as e:  # noqa: BLE001
            check(label, "coop" in str(e) or "合作" in str(e), str(e)[:70])

    print("[2] runner：coop 口径")
    check("rank_outcomes win 全员 win",
          rank_outcomes({"scores": [5, 5], "outcome": "win"}, 2, coop=True) == ["win", "win"])
    check("rank_outcomes loss 全员 loss",
          rank_outcomes({"scores": [1, 1], "outcome": "loss"}, 2, coop=True) == ["loss", "loss"])
    check("rank_outcomes 缺 outcome 记 draw",
          rank_outcomes({"scores": [1, 1]}, 2, coop=True) == ["draw", "draw"])

    game, cfg = load_game("dual-torch")
    check("build_config 下发 coop", cfg.get("coop") is True, str(cfg.get("coop")))
    seats = [
        _seat("__c_g", bots.tier1_guardian),
        _seat("__c_t", bots.tier2_tactician),
    ]
    r1 = run_match(game, seed=11, config=dict(cfg), seats=seats)
    r2 = run_match(game, seed=11, config=dict(cfg), seats=seats)
    check("两座同胜负", r1.outcomes[0] == r1.outcomes[1] and r1.outcomes[0] in ("win", "loss"),
          str(r1.outcomes))
    check("两座同分", r1.result["scores"][0] == r1.result["scores"][1], str(r1.result["scores"]))
    check("同 seed 两次结果一致", r1.outcomes == r2.outcomes and r1.result == r2.result)
    check("不进 team 口径", r1.teams is None and r1.winner_team is None)
    check("replay 带 coop", r1.replay["results"].get("coop") is True
          and r1.replay["results"].get("outcome") == r1.result.get("outcome"),
          str({k: r1.replay["results"].get(k) for k in ("coop", "outcome")}))

    print("[3] 实时驱动 SteppedMatch")
    drv = SteppedMatch(seed=11, game_slug="dual-torch",
                       seats_spec=[{"name": "dt_guardian", "kind": "baseline"},
                                   {"name": "dt_tactician", "kind": "baseline"}])
    check("driver.coop", drv.coop is True)
    check("driver 无组队", drv.team_ids is None)
    drv.start()
    guard = 0
    while not drv.finished and guard < 5000:
        drv.step()
        guard += 1
    end = drv.end_frame(0)
    check("终局落成", drv.finished, f"guard={guard}")
    oc = end.get("outcomes") or []
    check("end outcomes 全座一致", len(oc) == 2 and oc[0] == oc[1] and oc[0] in ("win", "loss"),
          str(oc))
    check("end winner 留空", end.get("winner") is None, str(end.get("winner")))
    check("end 带 coop/team_outcome", end.get("coop") is True
          and end.get("team_outcome") == oc[0], str({k: end.get(k) for k in ("coop", "team_outcome")}))
    check("end 两座同分", end.get("scores", [0, 0])[0] == end.get("scores", [0, 0])[1],
          str(end.get("scores")))
    rep = drv.replay()
    check("replay 带 coop", rep["results"].get("coop") is True
          and rep["results"].get("outcome") == oc[0])

    print("[4] agent_match：合作局落库不互算")
    mm = agent_match.create_match(
        seats=[{"type": "baseline", "id": "dt_guardian"},
               {"type": "baseline", "id": "dt_tactician"}],
        game_slug="dual-torch", affect_ladder=True, owner_id="local",
    )
    check("match 带 coop", mm.get("coop") is True)
    check("match outcomes 一致", mm["outcomes"][0] == mm["outcomes"][1], str(mm["outcomes"]))
    check("match outcome 对齐", mm.get("outcome") == mm["outcomes"][0], str(mm.get("outcome")))
    check("match 不写 rating", mm.get("rating") is None)
    check("match winner_seat 留空", mm.get("winner_seat") is None, str(mm.get("winner_seat")))
    mm2 = agent_match.create_match(
        seats=[{"type": "baseline", "id": "dt_guardian"}], fill="dt_tactician",
        game_slug="dual-torch", affect_ladder=False, owner_id="local",
    )
    check("create_match 的 fill 补齐 2 座队友",
          len(mm2.get("seats") or []) == 2 and mm2["seats"][1].get("id") == "dt_tactician",
          str(mm2.get("seats")))
    check("fill 局同样 coop 同胜负",
          mm2.get("coop") is True and mm2["outcomes"][0] == mm2["outcomes"][1],
          str(mm2.get("outcomes")))

    print("[5] live_session.fill_open_seats")
    s = live_session.create_session(
        game_slug="dual-torch",
        seats=[{"type": "agent"}, {"type": "agent"}],
    )
    sid = s["session_id"]
    n = live_session.fill_open_seats(sid, "dt_guardian")
    got = live_session.get_session(sid)
    check("两座空位都补上", n == 2, str(n))
    check("补成 baseline 且 ready",
          all(x["kind"] == "baseline" and x["ready"] for x in got["seats"]),
          str([(x["kind"], x["ready"]) for x in got["seats"]]))
    check("补完后 readiness 通过", live_session.readiness(sid)["ready"] is True)

    # 只缺一座：已认领/已 ready 的座不动
    s2 = live_session.create_session(
        game_slug="dual-torch",
        seats=[{"type": "agent"}, {"type": "agent"}],
    )
    sid2 = s2["session_id"]
    live_session.claim_seat(sid2, 0, owner_id="__c_owner")
    n2 = live_session.fill_open_seats(sid2, "dt_guardian")
    got2 = live_session.get_session(sid2)
    check("只补没人认领的那一座", n2 == 1, str(n2))
    check("已认领的座没被动",
          got2["seats"][0]["kind"] == "agent" and got2["seats"][0]["owner_id"] == "__c_owner",
          str(got2["seats"][0]))
    check("空座补成 baseline", got2["seats"][1]["kind"] == "baseline"
          and got2["seats"][1]["bot_name"] == "dt_guardian", str(got2["seats"][1]))
    try:  # 同一 owner 重复认领会报错，这里只想要「已认领座不动」的态
        live_session.claim_seat(sid2, 0, owner_id="__c_owner")
    except ValueError:
        pass
    try:
        live_session.fill_open_seats(sid2, "no_such_bot")
        check("未知档位被拒", False)
    except ValueError:
        check("未知档位被拒", True)

    print("[6] API：/api/agent/live/rooms 开局带 fill")
    from fastapi.testclient import TestClient
    from control_plane.main import app
    with TestClient(app) as c:
        tok = c.post("/api/agent/register", json={
            "agent": "test-coop-smoke", "model": "default",
        }).json()["token"]
        H = {"Authorization": f"Bearer {tok}"}
        r = c.post("/api/agent/live/rooms", headers=H, json={
            "game_slug": "dual-torch", "host_seat": 0,
            "seats": [{"type": "agent"}, {"type": "agent"}],
        })
        check("建房 201", r.status_code == 201, r.text[:200])
        room = r.json()
        sid = room["session_id"]
        r = c.post(f"/api/agent/live/rooms/{sid}/start", headers=H, json={})
        check("缺队友又不带 fill：409", r.status_code == 409, str(r.status_code))
        r = c.post(f"/api/agent/live/rooms/{sid}/seats/0/ready", headers=H,
                   json={"ready": True})
        check("0 号座 ready", r.status_code == 200, r.text[:160])
        r = c.post(f"/api/agent/live/rooms/{sid}/start", headers=H,
                   json={"fill": "no_such_bot"})
        check("fill 未知档位 400", r.status_code == 400, str(r.status_code))
        r = c.post(f"/api/agent/live/rooms/{sid}/start", headers=H,
                   json={"fill": "dt_guardian"})
        check("带 fill 开局 200", r.status_code == 200, r.text[:200])
        if r.status_code == 200:
            ok_body = r.json()
            check("filled == 1", ok_body.get("filled") == 1, str(ok_body.get("filled")))
            check("归位只剩 0 号座（1 号是基线队友）",
                  set(ok_body.get("seat_of") or {}) == {"0"},
                  str(ok_body.get("seat_of")))
        c.delete(f"/api/agent/live/rooms/{sid}", headers=H)

    print()
    if FAIL:
        print("FAILED:", ", ".join(FAIL))
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())