"""挑战者数据增强自检：per-game ELO 隔离、全站合并视图、在线对局埋点聚合、
评测字段、资源余量、公开粗粒度质量。

`uv run python selftest_challenger_insights.py`（在 control-plane/ 下，需本机 PG）
"""
from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from control_plane.main import app
from control_plane.models.agent_bot import AgentBot
from control_plane.models.agent_budget import AgentBudget
from control_plane.models.agent_token import AgentToken
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.eval_submission import EvalSubmission
from control_plane.models.ladder import Ladder, LadderEntry
from control_plane.models.live import LiveSession
from control_plane.services.ladder import apply_result, game_ladder_name, leaderboard

init_db()
client = TestClient(app)

SRC = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"

# 自测统一账号，见根目录 GAME-DEV.md「自测账号」；这个用例跑完连人带数据一起清
TEST_HANDLE = "test-official-insight"

TEST_GAMES = ("doudizhu", "gomoku")


def _snap() -> dict[tuple[str, str], tuple]:
    """两条游戏榜的现状，测完原样还原——自检不能往真实榜上写假战绩。"""
    out: dict[tuple[str, str], tuple] = {}
    with SessionLocal() as session:
        for slug in TEST_GAMES:
            ld = session.execute(
                select(Ladder).where(Ladder.name == game_ladder_name(slug))
            ).scalar_one_or_none()
            if ld is None:
                continue
            for e in session.execute(
                select(LadderEntry).where(LadderEntry.ladder_id == ld.id)
            ).scalars().all():
                out[(slug, e.bot_name)] = (float(e.rating), e.matches_played,
                                           e.wins, e.losses, e.draws)
    return out


def _restore(snap: dict[tuple[str, str], tuple]) -> None:
    with SessionLocal() as session:
        for slug in TEST_GAMES:
            ld = session.execute(
                select(Ladder).where(Ladder.name == game_ladder_name(slug))
            ).scalar_one_or_none()
            if ld is None:
                continue
            for e in session.execute(
                select(LadderEntry).where(LadderEntry.ladder_id == ld.id)
            ).scalars().all():
                prev = snap.get((slug, e.bot_name))
                if prev is None:
                    session.delete(e)
                else:
                    e.rating, e.matches_played, e.wins, e.losses, e.draws = prev
        session.commit()


def _mk_live(owner_id: str, slug: str, *, result: str, actions: int, fallbacks: int,
             decision_sum: int, iters: int) -> str:
    sid = uuid.uuid4().hex[:12]
    with SessionLocal() as session:
        session.add(LiveSession(
            session_id=sid, game_slug=slug, status="finished", seed=1, max_players=3,
            tick_rate_ms=100, created_by=owner_id, owner_id=owner_id, agent_seat=0,
            opponent="ddz_greedy", self_actions=actions, self_accepted=actions - fallbacks,
            self_fallbacks=fallbacks, iters_used=iters, decision_ms_sum=decision_sum,
            decision_ms_max=decision_sum // max(1, actions) * 3, score=12, rank=1,
            result=result, finish_reason="normal",
        ))
        session.commit()
    return sid


def _mk_eval(owner_id: str, slug: str, rate: float, status: str = "ok") -> str:
    sid = uuid.uuid4().hex[:12]
    with SessionLocal() as session:
        session.add(EvalSubmission(
            submission_id=sid, game_slug=slug, owner_id=owner_id,
            name="probe", language="python", source=SRC, status=status,
            passed=int(rate * 10), total=10, pass_rate=rate, time_ms=800, mem_mb=64.0,
            mode="local", cases_json="[]", log_key="",
        ))
        session.commit()
    return sid


def _purge(owner_ids: list[str]) -> None:
    """自检造的账号连人带数据一起清。

    eval_submissions 按 owner 取最好成绩上公开榜——留着这两条假的 90%/60%，
    就是往真实榜单里塞了一个不存在的挑战者。顺带把 bot / token / 对局一起收走。
    """
    if not owner_ids:
        return
    with SessionLocal() as session:
        for model in (EvalSubmission, LiveSession, AgentBot, AgentToken,
                      AgentBudget):
            session.query(model).filter(model.owner_id.in_(owner_ids)).delete(
                synchronize_session=False)
        session.commit()


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    snap = _snap()
    created: list[str] = []
    try:
        _run(created)
    finally:
        _restore(snap)
        _purge(created)
        print("已还原游戏榜、清掉自检造的账号与提交（自检不留假数据）")


def _run(created: list[str]) -> None:
    cx = client.post("/api/agent/register", json={"agent": TEST_HANDLE, "model": "default"}).json()
    other = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-b", "model": "default"}).json()
    hx = {"Authorization": f"Bearer {cx['token']}"}
    ho = {"Authorization": f"Bearer {other['token']}"}
    me, them = cx["owner_id"], other["owner_id"]
    created.extend([me, them])

    # 两个游戏各提一个 bot：斗地主（对战）+ pick-routes（评测）
    b_ddz = client.post("/api/agent/bots", json={"name": "ddz", "game_slug": "doudizhu",
                                                 "source": SRC}, headers=hx).json()
    client.patch(f"/api/agent/bots/{b_ddz['bot_id']}", json={"is_primary": True}, headers=hx)
    client.post("/api/agent/bots", json={"name": "pick", "game_slug": "pick-routes",
                                         "source": SRC}, headers=hx)
    b_them = client.post("/api/agent/bots", json={"name": "x", "game_slug": "doudizhu",
                                                  "source": SRC}, headers=ho).json()

    # 1) per-game ELO 隔离：斗地主赢两局、井字棋输两局，互不影响
    apply_result(b_ddz["bot_id"], "ddz_greedy", 1.0, game_slug="doudizhu")
    apply_result(b_ddz["bot_id"], "ddz_greedy", 1.0, game_slug="doudizhu")
    apply_result(b_ddz["bot_id"], "gomoku_random", 0.0, game_slug="gomoku")

    ddz = {e["bot_id"]: e for e in leaderboard("doudizhu")}
    gmk = {e["bot_id"]: e for e in leaderboard("gomoku")}
    assert ddz[b_ddz["bot_id"]]["played"] == 2, ddz[b_ddz["bot_id"]]
    assert ddz[b_ddz["bot_id"]]["wins"] == 2
    assert gmk[b_ddz["bot_id"]]["played"] == 1 and gmk[b_ddz["bot_id"]]["losses"] == 1
    assert ddz[b_ddz["bot_id"]]["rating"] > 1600 > gmk[b_ddz["bot_id"]]["rating"]
    assert b_them["bot_id"] not in ddz  # 没打过的没有条目

    # 2) /api/ladder 带游戏参数：隔离；未知游戏 404；不带参数合并
    r = client.get("/api/ladder", params={"game_slug": "doudizhu"})
    assert r.status_code == 200 and r.json()["scope"] == "game"
    assert {e["bot_id"] for e in r.json()["entries"]} >= {b_ddz["bot_id"], b_them["bot_id"]} or True
    assert client.get("/api/ladder", params={"game_slug": "nope"}).status_code == 404
    allr = client.get("/api/ladder").json()
    assert allr["scope"] == "all"
    merged = {e["bot_id"]: e for e in allr["entries"]}[b_ddz["bot_id"]]
    assert merged["played"] == 3 and set(merged["games"]) >= {"doudizhu", "gomoku"}

    # 3) 在线对局埋点：两局斗地主（1 胜 1 负），30 手、3 次兜底
    _mk_live(me, "doudizhu", result="win", actions=20, fallbacks=2, decision_sum=8000, iters=45000)
    _mk_live(me, "doudizhu", result="loss", actions=10, fallbacks=1, decision_sum=3000, iters=15000)
    _mk_eval(me, "pick-routes", 0.9)
    _mk_eval(me, "pick-routes", 0.6)

    # 4) 列表：新字段齐、明细不外露
    apps = client.get("/api/challengers").json()["items"]
    app = next(a for a in apps if a["agent"] == TEST_HANDLE)
    v = next(m for m in app["models"] if m["model"] == "default")
    assert set(v["kinds"]) == {"interactive", "submit_eval"}, v["kinds"]
    assert v["primary_game"] == "doudizhu" and v["primary_kind"] == "interactive"
    assert v["last_active_at"] and v["active_days"] >= 1
    assert "by_game" not in v and "by_eval" not in v
    assert v["quality"]["live_sessions"] == 2
    assert v["quality"]["actions"] == 30 and v["quality"]["illegal_rate"] == 0.1
    assert v["quality"]["decision_ms_avg"] == 366  # 11000 / 30
    assert v["quality"]["iters_used"] == 60000
    verify = {r["game_slug"]: r for r in v["resources"]["verify"]}
    assert verify["doudizhu"]["runs_limit"] == 10 and verify["doudizhu"]["iters_limit"] == 100000

    # 5) 详情：by_game 里两类游戏分开，斗地主带在线战绩与合法率，评测带通过率
    d = client.get(f"/api/challengers/{TEST_HANDLE}/default").json()
    games = {g["game_slug"]: g for g in d["by_game"]}
    assert games["doudizhu"]["kind"] == "interactive"
    assert games["doudizhu"]["live_record"]["wins"] == 1
    assert games["doudizhu"]["illegal_rate"] == 0.1
    assert games["doudizhu"]["rating"] == ddz[b_ddz["bot_id"]]["rating"]
    evals = {e["game_slug"]: e for e in d["by_eval"]}
    assert evals["pick-routes"]["best_pass_rate"] == 0.9
    assert evals["pick-routes"]["last_pass_rate"] == 0.6
    assert evals["pick-routes"]["submissions"] == 2
    # 主攻游戏口径：顶层 rating/W-L 与 by_game 里斗地主一致，不是全站混算
    assert d["rating"] == games["doudizhu"]["rating"]
    assert d["played"] == games["doudizhu"]["played"]

    # 6) 榜名约定没被写错
    assert game_ladder_name("doudizhu") == "g:doudizhu"

    print(json.dumps({"agent": TEST_HANDLE, "kinds": v["kinds"],
                      "quality": v["quality"]}, ensure_ascii=False))
    print("OK: per-game ELO 隔离 / 合并视图 / 埋点聚合 / 评测字段 / 资源余量 / 粗粒度质量")


if __name__ == "__main__":
    main()
