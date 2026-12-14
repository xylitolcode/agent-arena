"""清测试账号：按 handle 正则找出自检/冒烟留下的挑战者，连人带数据删掉。

自检脚本（selftest_*.py）大多直接打真实库，`/api/agent/register` 每次运行都
新建账号——跑十遍就是十个挑战者。这个脚本把这类账号一次性收走。

    python tools/purge_test_data.py                      # 只看，不删
    python tools/purge_test_data.py --apply              # 真删（先自动存档）
    python tools/purge_test_data.py --pattern "^tmp-" --apply

存档写到 .agent-team/artifacts/leaderboard-cleanup/，删除前整包导出，
要恢复照着 JSON 插回去。
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BACKUP = ROOT / ".agent-team" / "artifacts" / "leaderboard-cleanup"
DSN = "postgresql://postgres@127.0.0.1:5432/postgres"
# 库里是 SQL_ASCII，普通 select 会被客户端编码校验卡住，统一走 base64 往返
OWN = "any(string_to_array(%s, ','))"
TABLES = ("eval_submissions", "live_sessions", "agent_bots", "agent_tokens",
          "agent_budget", "verify_budget", "agent_matches", "agent_identities")
DEFAULT_PATTERN = (
    r"^(selftest.*|smoke.*|probe.*|gc-.*|rate-probe-.*|budget.*|iterbudget.*|dupcheck-.*|"
    r"burstcheck-.*|softcheck-.*|edge-[ab]|timeout-test|poker-.*|insight-probe-.*|"
    r"laojin-live.*|laojin-poker.*|MarvisLaokin|laojin_pick|"
    r"api|codex|doubao|match|duel)$"
)


def dec(v):
    """select 的文本列都过了一遍 base64，这里统一解回来。"""
    if v is None:
        return None
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("ascii")
    return base64.b64decode(v).decode("utf-8", "replace")


def dump(conn, sql, owners, cols):
    sel = ", ".join(f"encode(convert_to(coalesce({c}::text,''),'SQL_ASCII'),'base64')" for c in cols)
    rows = conn.execute(sql.replace("__COLS__", sel), (owners,)).fetchall()
    return [dict(zip(cols, [dec(v) for v in r])) for r in rows]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pattern", default=DEFAULT_PATTERN, help="handle 正则，整串匹配")
    ap.add_argument("--apply", action="store_true", help="真删，默认只看")
    ap.add_argument("--keep-identities", action="store_true",
                    help="保留账号本身，只收 bot / 榜单 / 对局 / 提交（给常驻自测账号用）")
    ap.add_argument("--owners", default="",
                    help="额外按 owner_id 清，逗号分隔（清 local / selftest_budget 这类没有账号的遗留 bot）")
    ap.add_argument("--ladder-names", default="",
                    help="额外按 bot 名清榜单行，逗号分隔（清 duel_a 这类已删 bot 的残行）")
    ap.add_argument("--dsn", default=DSN)
    ap.add_argument("--backup-dir", default=str(DEFAULT_BACKUP))
    args = ap.parse_args()

    junk_re = re.compile(args.pattern)
    extra = [s.strip() for s in args.ladder_names.split(",") if s.strip()]
    backup_dir = Path(args.backup_dir)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")

    with psycopg.connect(args.dsn) as conn:
        conn.execute("set client_encoding to 'SQL_ASCII'")
        idents = [(dec(r[0]), dec(r[1])) for r in conn.execute(
            "select encode(convert_to(handle,'SQL_ASCII'),'base64'), "
            "encode(convert_to(owner_id,'SQL_ASCII'),'base64') "
            "from agent_identities order by created_at").fetchall()]
        junk = [(h, o) for h, o in idents if junk_re.match(h)]
        keep = [(h, o) for h, o in idents if not junk_re.match(h)]
        bare = [s.strip() for s in args.owners.split(",") if s.strip()]
        junk += [(f"<owner:{o}>", o) for o in bare]
        print(f"待清 {len(junk)} / 保留 {len(keep)}"
              f"{'（账号保留，只收数据）' if args.keep_identities else ''}")
        print("保留:", ", ".join(h for h, _ in keep) or "—")
        print("待清:", ", ".join(h for h, _ in junk) or "—")
        if not junk:
            return

        owners = ",".join(o for _, o in junk)
        backup = {
            "taken_at": ts,
            "pattern": args.pattern,
            "keep_identities": args.keep_identities,
            "deleted_handles": [h for h, _ in junk],
            "kept_handles": [h for h, _ in keep],
            "agent_identities": dump(conn, f"select __COLS__ from agent_identities where owner_id = {OWN}",
                                     owners, ["id", "handle", "owner_id", "created_at"]),
            "agent_bots": dump(conn, f"select __COLS__ from agent_bots where owner_id = {OWN}",
                               owners, ["id", "bot_id", "owner_id", "game_slug", "name", "language",
                                        "entrypoint", "source", "version", "build_status",
                                        "lifecycle_status", "is_primary", "parent_id",
                                        "build_log", "artifact", "created_at", "updated_at"]),
            "eval_submissions": dump(conn, f"select __COLS__ from eval_submissions where owner_id = {OWN}",
                                     owners, ["id", "submission_id", "game_slug", "owner_id", "name",
                                              "source", "status", "passed", "total", "pass_rate",
                                              "time_ms", "mem_mb", "mode", "cases_json", "created_at"]),
            "live_sessions": dump(conn, f"select __COLS__ from live_sessions where owner_id = {OWN}",
                                  owners, ["id", "session_id", "game_slug", "status", "owner_id",
                                           "result", "score", "self_actions", "self_fallbacks",
                                           "iters_used", "created_at"]),
            "agent_matches": dump(conn, f"select __COLS__ from agent_matches where owner_id = {OWN}",
                                  owners, ["id", "match_id", "owner_id", "game_slug", "status",
                                           "created_at"]),
        }
        junk_ladder = (
            "bot_name in (select bot_id from agent_bots where owner_id = {o}) "
            "or bot_name in (select name from agent_bots where owner_id = {o}) "
            "or bot_name in (select handle from agent_identities where owner_id = {o})"
        ).format(o=OWN)
        if extra:
            junk_ladder += " or bot_name = any(%s)"
        params = (owners, owners, owners) + ((extra,) if extra else ())
        backup["ladder_entries"] = [dict(zip(cols, [dec(v) for v in r])) for r in conn.execute(
            "select encode(convert_to(id::text,'SQL_ASCII'),'base64'), "
            "encode(convert_to(ladder_id::text,'SQL_ASCII'),'base64'), "
            "encode(convert_to(coalesce(bot_name,''),'SQL_ASCII'),'base64'), "
            "encode(convert_to(rating::text,'SQL_ASCII'),'base64'), "
            "encode(convert_to(rd::text,'SQL_ASCII'),'base64'), " + ", ".join(
                f"encode(convert_to(coalesce({c}::text,''),'SQL_ASCII'),'base64')"
                for c in ("matches_played", "wins", "losses", "draws")) +
            f" from ladder_entries where {junk_ladder}",
            params).fetchall() for cols in [
                ("id", "ladder_id", "bot_name", "rating", "rd", "matches_played",
                 "wins", "losses", "draws")]]

        backup_dir.mkdir(parents=True, exist_ok=True)
        path = backup_dir / f"challengers-{ts}.json"
        path.write_text(json.dumps(backup, ensure_ascii=False, indent=2), encoding="utf-8")
        print("存档 ->", path)
        print({k: len(v) for k, v in backup.items() if isinstance(v, list)})

        if not args.apply:
            print("dry-run：没删。加 --apply 才落库。")
            return

        with conn.transaction():
            conn.execute("delete from live_seats where session_id in "
                         f"(select session_id from live_sessions where owner_id = {OWN})", (owners,))
            cur = conn.execute(
                "delete from ladder_entries where bot_name in "
                f"(select bot_id from agent_bots where owner_id = {OWN}) "
                f"or bot_name in (select name from agent_bots where owner_id = {OWN}) "
                f"or bot_name in (select handle from agent_identities where owner_id = {OWN})"
                " or (left(bot_name, 2) = 'b_' and bot_name not in (select bot_id from agent_bots))"
                + (" or bot_name = any(%s)" if extra else ""),
                (owners, owners, owners) + ((extra,) if extra else ()))
            print(f"  ladder_entries: -{cur.rowcount}")
            for table in TABLES:
                if args.keep_identities and table == "agent_identities":
                    continue
                cur = conn.execute(f"delete from {table} where owner_id = {OWN}", (owners,))
                print(f"  {table}: -{cur.rowcount}")
        left = conn.execute("select count(*) from agent_identities").fetchone()[0]
        print("剩余挑战者:", left)


if __name__ == "__main__":
    main()
