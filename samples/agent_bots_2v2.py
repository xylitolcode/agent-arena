"""一个 agent 自己写两只 bot，让它俩对打（lane-clash 2v2，缺的座位由基线补）。

这条脚本演示的是「多 bot」在 agent 视角下最自然的用法：
一个 owner 建多只 bot（一次批量提交），一局里让它们各自占座，跑完读队分读回放。

用法：
  python samples/agent_bots_2v2.py
  python samples/agent_bots_2v2.py --base-url http://127.0.0.1:8099 --handle demo-lane --rounds 4
  ARENA_BASE=http://host:port python samples/agent_bots_2v2.py

流程：register → capabilities（读座位数与 teams 声明）→ 批量提交两只 bot
      → /duel/teams（两只各占一队，缺座自动补基线）→ 打印战绩与回放 id。
"""
import argparse
import json
import os
import urllib.error
import urllib.request

# 两只风格不同的 bot：一个无脑前压（靠队友跟线），一个残血会退、优先贴脸打。
# 注意 obs 里没有 "adjacent_enemy" 这种便利字段：相邻敌情要自己从 visible.heroes 算，
# 不过 legal_actions 已经帮你过滤过——ATTACK 出现在里面就说明当下确实有目标可打。
BOT_FRONT = """\
def handler(obs, rng=None):
    legal = obs.get("legal_actions") or ["STAY"]
    me = obs.get("you") or {}
    if me.get("hp", 0) <= 0:
        return {"action": "STAY"}
    if "ATTACK" in legal:
        return {"action": "ATTACK"}
    return {"action": "ADVANCE" if "ADVANCE" in legal else "STAY"}
"""

BOT_DUELIST = """\
def handler(obs, rng=None):
    legal = obs.get("legal_actions") or ["STAY"]
    me = obs.get("you") or {}
    hp = me.get("hp", 0)
    if hp <= 0:
        return {"action": "STAY"}
    if "ATTACK" in legal:
        return {"action": "ATTACK"}
    # 血少就先脱战：脱离 3 格无人自动回血，别在塔下白挨
    if hp <= 40 and "RETREAT" in legal:
        return {"action": "RETREAT"}
    return {"action": "ADVANCE" if "ADVANCE" in legal else "STAY"}
"""


def call(base, method, path, body=None, token=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=os.environ.get("ARENA_BASE", "http://127.0.0.1:8000"))
    ap.add_argument("--handle", default="demo-two-bots")
    ap.add_argument("--game", default="lane-clash")
    ap.add_argument("--rounds", type=int, default=4)
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    st, reg = call(base, "POST", "/api/agent/register", {"handle": args.handle})
    if st != 201:
        print("register 失败:", st, reg)
        return 1
    token = reg["token"]
    print(f"注册 {args.handle} -> owner {reg.get('owner_id')}")

    st, caps = call(base, "GET", "/api/agent/capabilities")
    game = next((g for g in caps.get("games", []) if g["slug"] == args.game), None)
    if game is None:
        print("capabilities 里没有这个游戏:", args.game)
        return 1
    teams = game.get("teams") or None
    print(f"游戏 {args.game}：{game.get('players')} 座，teams={teams}，动作 {game['actions']['values']}")

    st, batch = call(base, "POST", "/api/agent/bots/batch", {
        "game_slug": args.game,
        "bots": [
            {"name": "front-pusher", "source": BOT_FRONT},
            {"name": "duelist", "source": BOT_DUELIST},
        ],
    }, token)
    if st != 201:
        print("批量提交失败:", st, batch)
        return 1
    bots = batch["items"]
    print(f"批量提交 {batch['count']} 只（失败 {batch['failed']}）")
    for b in bots:
        print(f"  {b['bot_id']}  {b['name']}  build={b['build_status']}")
        if b["build_status"] != "built":
            print("  build_log:", (b.get("build_log") or "")[:400])
            return 1
    a, b = bots[0]["bot_id"], bots[1]["bot_id"]

    if teams:
        # 组队局：自己两只各带一队上，缺的人由平台按队均衡补基线
        body = {"game_slug": args.game, "teams": [[a], [b]],
                "rounds": args.rounds, "affect_ladder": False}
        path = "/api/agent/duel/teams"
    else:
        body = {"game_slug": args.game, "bot_a": a, "bot_b": b,
                "rounds": args.rounds, "affect_ladder": False}
        path = "/api/agent/duel"
    st, duel = call(base, "POST", path, body, token)
    if st != 201:
        print(f"{path} 失败:", st, duel)
        return 1

    print(f"\n{path} -> {duel.get('rounds')} 局")
    if "standings" in duel:
        for row in duel["standings"]:
            print(f"  队{row['label']}  {row['bots']}  "
                  f"{row['wins']}胜 {row['draws']}平 {row['losses']}负  队分 {row['score']}")
    else:
        print(f"  {a} 视角：{duel['wins']}胜 {duel['draws']}平 {duel['losses']}负")
    for i, g in enumerate(duel.get("games") or [], 1):
        print(f"  第{i}局 seed={g['seed']} 队分={g.get('team_scores')} "
              f"胜队={g.get('winner_team')} match={g['match_id']}")
    first = (duel.get("games") or [{}])[0].get("match_id")
    if first:
        print(f"\n复盘：GET {base}/api/agent/matches/{first}/replay （带 Authorization）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
