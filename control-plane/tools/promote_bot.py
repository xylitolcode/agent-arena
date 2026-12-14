"""挑战者转正：把榜上打出来的强 bot 固化成游戏内置基线（builtin）。

榜单上的强 bot 是活的——挑战者随时可以改、可以退。要用它们当标尺，就得
「转正」：把源码从 agent_bots 抽出来，写进游戏包，登记到 manifest 的
`backend.builtins` 里，带等级（入门 / 初级 / 进阶）。

    python tools/promote_bot.py --list                       # 看各游戏谁够格
    python tools/promote_bot.py --list --game gomoku
    python tools/promote_bot.py --bot b_7d27fa5f             # dry-run，打印将要做什么
    python tools/promote_bot.py --bot b_7d27fa5f --apply     # 真写文件 + 改 manifest
    python tools/promote_bot.py --bot b_7d27fa5f --apply --retire   # 顺手把挑战者那只下线

等级怎么定：看它跟这个游戏现有基线比。rating ≥ 进阶基线 → hard；落在初级与
进阶之间 → medium；其余 → easy。想强行指定就 `--level hard`。

不改数据库结构，删的是 agent_bots 行和它在榜上的那一行（`--retire` 才删，
删前存档到 .agent-team/artifacts/leaderboard-cleanup/）。改完要重启
control-plane，清单才有缓存外的变化。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAMES = ROOT / "games"
BACKUP = ROOT / ".agent-team" / "artifacts" / "leaderboard-cleanup"
LEVEL_CN = {"easy": "入门", "medium": "初级", "hard": "进阶"}


def _slugify(text: str) -> str:
    out = re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()
    return out or "bot"


def _load_manifest(slug: str) -> dict:
    return json.loads((GAMES / slug / "manifest.json").read_text(encoding="utf-8"))


def _builtins_ratings(slug: str) -> dict[str, float]:
    from control_plane.services import ladder

    return {r["bot_id"]: float(r["rating"]) for r in ladder.leaderboard(slug)}


def _pick_level(rating: float, base: dict[str, float], manifest: dict) -> str:
    """按现有基线的实际分数带定档。

    不按「level 字段」比——基线之间分数可能倒挂（初级的比进阶的分高），
    按 level 比会把一堆只比初级强一点的也顶成进阶。这里看它在这组基线分
    数带上落到哪：达到/超过最强基线 → 进阶；进到六成以上 → 初级；其余入门。
    """
    scores = [base[b["id"]] for b in manifest["backend"]["builtins"] if b["id"] in base]
    if not scores:
        return "easy"
    top, bottom = max(scores), min(scores)
    span = max(top - bottom, 40.0)  # 基线挨太近时给个最小跨度，别一浮点就跳档
    pos = (rating - bottom) / span
    if pos >= 1.0:
        return "hard"
    if pos >= 0.6:
        return "medium"
    return "easy"


def _candidates(game: str | None) -> list[dict]:
    from control_plane.models.agent_bot import AgentBot
    from control_plane.models.db import SessionLocal
    from control_plane.plugins import registry
    from sqlalchemy import select

    out: list[dict] = []
    with SessionLocal() as session:
        bots = {b.bot_id: b for b in session.execute(select(AgentBot)).scalars()}
    for g in registry.list_games():
        slug = g["slug"]
        if game and slug != game:
            continue
        if g.get("protocol") == "submit_eval":
            continue  # 评测题没有对手，没有转正一说
        manifest = _load_manifest(slug)
        ratings = _builtins_ratings(slug)
        builtin_ids = {b["id"] for b in manifest["backend"]["builtins"]}
        for row in _rows(slug):
            bid = row["bot_id"]
            if bid in builtin_ids or bid not in bots:
                continue
            out.append({
                "game": slug,
                "bot_id": bid,
                "name": bots[bid].name,
                "owner": bots[bid].owner_id,
                "rating": float(row["rating"]),
                "played": row.get("played", 0),
                "wins": row.get("wins", 0),
                "level": _pick_level(float(row["rating"]), ratings, manifest),
                "source_len": len(bots[bid].source or ""),
            })
    out.sort(key=lambda x: (x["game"], -x["rating"]))
    return out


def _rows(slug: str) -> list[dict]:
    from control_plane.services import ladder

    return ladder.leaderboard(slug)


def _write_module(slug: str, bot: dict, builtin_id: str) -> tuple[str, Path]:
    """把源码落成 games/<slug>/promoted_<id>.py，返回 (handler 引用, 路径)。"""
    module = f"promoted_{builtin_id}"
    path = GAMES / slug / f"{module}.py"
    header = (
        f'"""转正自挑战者 {bot["owner"]} 的 bot `{bot["name"]}`（{bot["bot_id"]}）。\n\n'
        f'转正时间：{datetime.now():%Y-%m-%d %H:%M}，转正时 rating {bot["rating"]:.2f}，'
        f'战绩 {bot["played"]} 场 {bot["wins"]} 胜。\n'
        f'源码原样保留，只做文件化；契约同其它内置 bot：handler(obs, rng) -> {{"action": ...}}。\n"""\n'
    )
    path.write_text(header + bot["source"].rstrip() + "\n", encoding="utf-8")
    return f"{module}:handler", path


def _patch_manifest(slug: str, entry: dict) -> Path:
    """把新基线塞进 backend.builtins，尽量只动那一段文本。"""
    path = GAMES / slug / "manifest.json"
    raw = path.read_text(encoding="utf-8")
    manifest = json.loads(raw)
    ids = [b["id"] for b in manifest["backend"]["builtins"]]
    if entry["id"] in ids:
        raise SystemExit(f"清单里已经有 {entry['id']}，先人工处理")
    manifest["backend"]["builtins"].append(entry)

    pattern = re.compile(r'(?ms)^    "builtins": \[\n.*?^    \],$')
    block = json.dumps(manifest["backend"]["builtins"], ensure_ascii=False, indent=2)
    block = "\n".join(("    " + ln) if ln else ln for ln in block.splitlines())
    new = f'    "builtins": {block},'
    raw2, n = pattern.subn(lambda _m: new, raw, count=1)
    if n != 1:
        raise SystemExit("找不到 builtins 段，清单格式可能变了，人工处理")
    path.write_text(raw2, encoding="utf-8")
    return path


def _retire(bot: dict) -> Path:
    """下线原挑战者 bot：存档 agent_bots 行 + 删它的榜单行。"""
    import psycopg

    BACKUP.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = BACKUP / f"promoted-{bot['bot_id']}-{stamp}.json"
    with psycopg.connect("postgresql://postgres@127.0.0.1:5432/postgres") as conn:
        conn.execute("set client_encoding to 'SQL_ASCII'")
        row = conn.execute(
            "select encode(convert_to(coalesce(name,''),'SQL_ASCII'),'base64'), "
            "encode(convert_to(coalesce(source,''),'SQL_ASCII'),'base64'), "
            "encode(convert_to(coalesce(owner_id,''),'SQL_ASCII'),'base64'), game_slug "
            "from agent_bots where bot_id = %s", (bot["bot_id"],)).fetchone()
        import base64

        dump = {
            "taken_at": stamp,
            "bot_id": bot["bot_id"],
            "name": base64.b64decode(row[0]).decode("utf-8", "replace") if row else bot["name"],
            "owner_id": base64.b64decode(row[2]).decode("utf-8", "replace") if row else bot["owner"],
            "game_slug": row[3] if row else bot["game"],
            "source": base64.b64decode(row[1]).decode("utf-8", "replace") if row else bot["source"],
        }
        path.write_text(json.dumps(dump, ensure_ascii=False, indent=2), encoding="utf-8")
        with conn.transaction():
            conn.execute("delete from ladder_entries where bot_name = %s", (bot["bot_id"],))
            conn.execute("delete from agent_bots where bot_id = %s", (bot["bot_id"],))
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default=None)
    ap.add_argument("--bot", default=None, help="bot_id；--list 时可省略")
    ap.add_argument("--level", choices=sorted(LEVEL_CN), default=None)
    ap.add_argument("--id", default=None, help="内置 id，默认 <游戏>_<名字>")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--retire", action="store_true", help="同时下线原挑战者 bot")
    args = ap.parse_args()

    if args.list or not args.bot:
        rows = _candidates(args.game)
        if not rows:
            print("没有可转正的 bot（各游戏榜上只有内置基线）")
            return
        print(f"{'game':14} {'rating':>8} {'等级':6} {'bot_id':14} 名字 / owner")
        for r in rows:
            print(f"{r['game']:14} {r['rating']:8.2f} {LEVEL_CN[r['level']]:6} "
                  f"{r['bot_id']:14} {r['name']} / {r['owner']}")
        print("\n挑一个：--bot <bot_id> 看它会被怎么处理，加 --apply 才落盘")
        return

    from control_plane.models.agent_bot import AgentBot
    from control_plane.models.db import SessionLocal
    from sqlalchemy import select

    with SessionLocal() as session:
        row = session.execute(
            select(AgentBot).where(AgentBot.bot_id == args.bot)).scalar_one_or_none()
        if row is None:
            raise SystemExit(f"库里没有 bot {args.bot}")
        bot = {
            "game": row.game_slug,
            "bot_id": row.bot_id,
            "name": row.name,
            "owner": row.owner_id,
            "source": row.source or "",
        }
    if args.game and bot["game"] != args.game:
        raise SystemExit(f"bot 属于 {bot['game']}，和你给的 --game {args.game} 不一致")

    graded = {r["bot_id"]: r for r in _candidates(bot["game"])}
    stat = graded.get(bot["bot_id"])
    if stat is None:
        raise SystemExit("它不在该游戏榜上（未上榜 / 已在定级期外没成绩），没法定档")
    bot.update(rating=stat["rating"], played=stat["played"], wins=stat["wins"])
    manifest = _load_manifest(bot["game"])
    level = args.level or _pick_level(bot["rating"], _builtins_ratings(bot["game"]), manifest)
    builtin_id = args.id or f"{_slugify(bot['game'])}_{_slugify(bot['name'])}"
    entry = {
        "id": builtin_id,
        "level": level,
        "label": f"{bot['name']}（{LEVEL_CN[level]}）",
        "handler": f"promoted_{builtin_id}:handler",
        "desc": (f"挑战者 {bot['owner']} 打进榜单后转正：转正时 rating {bot['rating']:.2f}，"
                 f"{bot['played']} 场 {bot['wins']} 胜"),
        "promoted": True,
        "promoted_at": datetime.now().strftime("%Y-%m-%d"),
    }

    print(f"bot      {bot['bot_id']} · {bot['name']} @ {bot['game']}")
    print(f"战绩     rating {bot['rating']:.2f}，{bot['played']} 场 {bot['wins']} 胜")
    print(f"定档     {level}（{LEVEL_CN[level]}）")
    print(f"内置 id  {builtin_id}")
    print(f"handler  {entry['handler']}")
    print(f"文件     games/{bot['game']}/promoted_{builtin_id}.py")
    print(f"清单     games/{bot['game']}/manifest.json 的 backend.builtins 追加一条")
    if args.retire:
        print(f"下线     删除 agent_bots {bot['bot_id']} 与它在榜上的那一行（先存档）")
    if not args.apply:
        print("\ndry-run：什么都没动。加 --apply 落盘。")
        return

    handler, path = _write_module(bot["game"], bot, builtin_id)
    assert handler == entry["handler"]
    manifest_path = _patch_manifest(bot["game"], entry)
    print(f"已写 {path.relative_to(ROOT)}")
    print(f"已改 {manifest_path.relative_to(ROOT)}")
    if args.retire:
        saved = _retire(bot)
        print(f"已下线原 bot，存档 {saved.relative_to(ROOT)}")
    print("\n重启让清单生效：docker compose -f deploy/docker-compose.yml up -d control-plane")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "control-plane" / "src"))
    main()
