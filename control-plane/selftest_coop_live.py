"""合作局实时房端到端冒烟：一个 agent 座（HTTP 长轮询出招）+ 开局 fill 补的内置基线队友。

跑法：control-plane/.venv/Scripts/python.exe selftest_coop_live.py

覆盖：建房 → 认领/ready → /start 带 fill 补队友 → 循环 /turn、/actions 把「双炬」打完
     → 终局 end 帧两座同胜负（coop）、对局落库 finished、合作局不写 ELO 榜单。
"""
from __future__ import annotations

import importlib.util
import random
import sys
import time
from pathlib import Path

import selftest_clean  # noqa: E402  自测收尸

from fastapi.testclient import TestClient
from sqlalchemy import select

from control_plane.main import app
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.ladder import Ladder, LadderEntry
from control_plane.plugins import registry

FAIL: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


def _load_bots():
    path = Path(__file__).resolve().parent.parent / "games" / "dual-torch" / "bots.py"
    spec = importlib.util.spec_from_file_location("dual_torch_bots_live", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _ladder_rows(slug: str) -> set[str]:
    with SessionLocal() as s:
        rows = s.execute(
            select(LadderEntry.bot_name).join(Ladder, LadderEntry.ladder_id == Ladder.id)
            .where(Ladder.name == f"g:{slug}")
        ).scalars().all()
        return set(rows)


def main() -> int:
    registry.reload()
    init_db()
    selftest_clean.auto()
    bots = _load_bots()

    with TestClient(app) as c:
        tok = c.post("/api/agent/register", json={
            "agent": "test-coop-live", "model": "default",
        }).json()["token"]
        H = {"Authorization": f"Bearer {tok}"}
        ladder_before = _ladder_rows("dual-torch")

        r = c.post("/api/agent/live/rooms", headers=H, json={
            "game_slug": "dual-torch", "host_seat": 0, "tick_rate_ms": 30,
            "seats": [{"type": "agent"}, {"type": "agent"}],
            "seed": 11,
        })
        check("建房 201", r.status_code == 201, r.text[:160])
        sid = r.json()["session_id"]
        c.post(f"/api/agent/live/rooms/{sid}/seats/0/ready", headers=H, json={"ready": True})
        r = c.post(f"/api/agent/live/rooms/{sid}/start", headers=H,
                   json={"fill": "dt_guardian"})
        check("开局 200 且补了 1 座", r.status_code == 200 and r.json().get("filled") == 1,
              r.text[:160])

        rng = random.Random(11)
        actions_sent = 0
        end = None
        t0 = time.time()
        while time.time() - t0 < 60:
            r = c.get(f"/api/agent/live/rooms/{sid}/seats/0/turn", headers=H,
                      params={"timeout_ms": 300})
            if r.status_code != 200:
                check("turn 轮询 200", False, r.text[:160])
                break
            snap = r.json()
            if snap.get("finished"):
                end = snap.get("end") or {}
                break
            if snap.get("awaiting_you"):
                obs = {"you": snap.get("private"), "visible": snap.get("state"),
                       "legal_actions": snap.get("legal_actions") or []}
                if not obs["legal_actions"]:
                    continue
                act = bots.tier1_guardian(obs, rng)["action"]
                a = c.post(f"/api/agent/live/rooms/{sid}/seats/0/actions", headers=H,
                           json={"action": act, "iters": 1})
                if a.status_code == 200 and a.json().get("accepted"):
                    actions_sent += 1
        check("对局打完拿到 end 帧", end is not None, f"actions={actions_sent}")
        if end:
            oc = end.get("outcomes") or []
            check("end outcomes 两座一致", len(oc) == 2 and oc[0] == oc[1], str(oc))
            check("end 带 coop/team_outcome",
                  end.get("coop") is True and end.get("team_outcome") == oc[0],
                  str({k: end.get(k) for k in ("coop", "team_outcome")}))
            check("end 两座同分", end.get("scores", [0])[0] == end.get("scores", [0, 0])[1],
                  str(end.get("scores")))
        time.sleep(0.3)
        g = c.get(f"/api/agent/live/rooms/{sid}")
        check("会话落库 finished", g.status_code == 200 and g.json()["status"] == "finished",
              str(g.json().get("status") if g.status_code == 200 else g.status_code))
        check("合作局没写 ELO 榜", _ladder_rows("dual-torch") == ladder_before,
              str(_ladder_rows("dual-torch") - ladder_before))

        # /api/games 的视图里带 coop 标记
        gv = c.get("/api/games").json()
        games = gv.get("games", gv) if isinstance(gv, dict) else gv
        me = next((x for x in games if x.get("slug") == "dual-torch"), None)
        check("/api/games 视图带 coop", me is not None and me.get("coop") is True,
              str(me.get("coop") if me else None))

    print()
    if FAIL:
        print("FAILED:", ", ".join(FAIL))
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())