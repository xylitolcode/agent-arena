#!/usr/bin/env python
"""平台/游戏解耦检查（GAME-DEV.md「平台插槽与沙盘归属」硬约束的可执行版本）。

规则：
  SLUG      平台层出现具体游戏 slug
  FRAME     公共类型里出现游戏专属字段（poker?/ddz?/moba?）
  FRAME-T   公共类型里定义游戏专属 frame 接口（PokerFrame / DdzFrame / MobaFrame ...）
  ACTION    平台页硬编码动作中文名表（ACTION_LABEL / 同类 Record）
  EVENT     平台层写后端英文事件的正则翻译
  BOTID     平台层硬编码档位 / 内置 bot id
  BOARD     平台页按 board 字面量分支（board === 'poker' 这类）
  FRAME-FB  board.frameFrom* 里出现游戏专属字段（TASK-112：应写沙盘 adapt；存量 fallback 白名单不报）
  ADAPT     沙盘导出了 adapt 但缺 live/replay，或函数体带 await/DOM/请求等副作用（TASK-113，只提示不拦）

豁免：行内加注释 `// platform-decoupling-ok: 理由` 可放行该行。

用法：
  python scripts/check_platform_decoupling.py            # 检查，有违规退出码 1
  python scripts/check_platform_decoupling.py --report   # 只报告不失败（P1 清污期间用）
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web" / "src"
GAMES = ROOT / "games"

# 平台层：任何游戏知识都不许出现在这里
PLATFORM_DIRS = [WEB / "pages", WEB / "lib", WEB / "components"]
PLATFORM_FILES = [WEB / "lib" / "labels.ts", WEB / "games" / "types.ts"]
# 沙盘 / 渲染器：允许出现游戏知识
GAME_LAYER = [WEB / "games" / "boards"]

EXEMPT = "platform-decoupling-ok"

# 动作中文名表的特征：一张 Record 里塞着大写动作 token
ACTION_TOKENS = re.compile(
    r"""['"](?:FOLD|CHECK|CALL|RAISE:[^'"]*|BID:\d|PASS|PLAY:[^'"]*|ADVANCE|RETREAT|ATTACK|
         UP|DOWN|LEFT|RIGHT|STAY|N|S|E|W)['"]""",
    re.X,
)
ACTION_LABEL_DEF = re.compile(r"\bACTION_LABEL\b|\bACTION_TEXT\b|\bACTION_NAMES?\b")
# 后端事件串的正则翻译（"seat0 ate food" 这类）
EVENT_REGEX = re.compile(
    r"""\^\s*seat\(|ate food|plays \\S|wins \(-?\\d\+\)|hand \\d\+: seat|seat\\d\+\s+wins""",
    re.X,
)
BOT_ID = re.compile(r"\b(?:tier[0-9]_\w+|gomoku_\w+|texas_\w+|ddz_\w+|lane_\w+)\b")
BOARD_BRANCH = re.compile(r"""board\s*===\s*['"][a-z0-9_-]+['"]""")
GAME_FRAME_KEY = re.compile(r"^\s*(poker|ddz|moba|mahjong|chess)\?\s*:", re.M)
GAME_FRAME_IFACE = re.compile(r"\b(?:interface|type)\s+(Poker|Ddz|Moba|Mahjong|Chess)\w*(?:Frame|View|State)\b")

# TASK-112: raw→ViewFrame 归一的游戏知识应写在沙盘 adapt；board.frameFrom* 只留存量兜底。
BOARD_DIR = WEB / "games" / "boards"
BOARD_FRAME_FN = re.compile(r"function\s+(frameFromLiveState|frameFromReplayTurn)\b")
BOARD_FRAME_FIELD = re.compile(
    r"\b(hand|hands|cards|bottom|last_play|to_act|street_name|win_line|last_move|"
    r"heroes|structures|landlord|role|cards_left|played|bid|mult|moba|poker|ddz)\b"
)
# 存量 fallback 渲染器（逻辑已迁 games/<slug>/sandbox 的 adapt，这些保留兜底副本，不算新增耦合）
BOARD_FRAME_BASELINE = {"grid2d.ts", "gomoku.ts", "poker.ts", "doudizhu.ts", "lane.ts"}

# TASK-113: 沙盘一旦导出 adapt，就该是 live+replay 双通道、且同步纯函数。只提示，不算耦合违规。
ADAPT_DECL = re.compile(r"export\s+const\s+adapt\s*=\s*\{")
ADAPT_KEY = re.compile(r"^\s*(live|replay)\s*(?:\(|:)", re.M)
ADAPT_SIDE_EFFECT = re.compile(r"\bawait\b|\bdocument\.|\bwindow\.|\bfetch\s*\(|XMLHttpRequest|\blocalStorage\b|\bsetTimeout\b")


def game_slugs() -> list[str]:
    if not GAMES.is_dir():
        return []
    return sorted(p.name for p in GAMES.iterdir() if p.is_dir() and (p / "manifest.json").is_file())


def iter_platform_files():
    seen: set[Path] = set()
    for d in PLATFORM_DIRS:
        if d.is_dir():
            for p in list(d.rglob("*.ts")) + list(d.rglob("*.tsx")):
                if any(str(p).startswith(str(g)) for g in GAME_LAYER):
                    continue
                if p not in seen:
                    seen.add(p)
                    yield p
    for p in PLATFORM_FILES:
        if p.is_file() and p not in seen:
            seen.add(p)
            yield p
    # games/ 顶层是平台公共层（sandbox 适配器 / descriptor 派生 / fallback 注册），也要扫；
    # boards/ 与 games/<slug>/ 属游戏层，跳过。
    for p in sorted((WEB / "games").glob("*.ts")):
        if p.is_file() and p not in seen:
            seen.add(p)
            yield p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="只报告，不返回失败码")
    args = ap.parse_args()

    slugs = game_slugs()
    slug_re = re.compile(r"\b(" + "|".join(re.escape(s) for s in slugs) + r")\b") if slugs else None

    findings: list[tuple[str, str, int, str, str]] = []  # rule, file, line, text, why

    for path in iter_platform_files():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(ROOT).as_posix()
        for i, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith(("//", "*", "/*")):
                continue
            if EXEMPT in raw:
                continue
            text = line[:140]

            if slug_re and slug_re.search(line):
                findings.append(("SLUG", rel, i, text, "平台层出现游戏 slug"))
            if GAME_FRAME_KEY.search(raw) and path.name == "types.ts":
                findings.append(("FRAME", rel, i, text, "公共 ViewFrame 吸收游戏专属字段"))
            if GAME_FRAME_IFACE.search(raw) and path.name == "types.ts":
                findings.append(("FRAME-T", rel, i, text, "公共类型里定义游戏专属 frame"))
            if ACTION_LABEL_DEF.search(line):
                findings.append(("ACTION", rel, i, text, "平台页硬编码动作名表"))
            elif ACTION_TOKENS.search(line) and "Record<" in line:
                findings.append(("ACTION", rel, i, text, "动作 token 映射表应在沙盘 labels"))
            if EVENT_REGEX.search(line):
                findings.append(("EVENT", rel, i, text, "平台层用正则解析后端事件串"))
            if BOT_ID.search(line):
                findings.append(("BOTID", rel, i, text, "平台层硬编码档位/内置 bot id"))
            if BOARD_BRANCH.search(line):
                findings.append(("BOARD", rel, i, text, "平台页按 board 字面量分支"))

    # types.ts 多行 interface 里的游戏字段（上面按行扫会漏缩进块外的情形，这里再兜一次）
    types_ts = WEB / "games" / "types.ts"
    if types_ts.is_file():
        src = types_ts.read_text(encoding="utf-8")
        for m in GAME_FRAME_KEY.finditer(src):
            ln = src[: m.start()].count("\n") + 1
            line = src.splitlines()[ln - 1].strip()
            if EXEMPT not in line:
                findings.append(("FRAME", "web/src/games/types.ts", ln, line[:140], "公共 ViewFrame 吸收游戏专属字段"))

    # TASK-112：新 board 文件不许再往 frameFrom* 里塞游戏字段（归一写沙盘 adapt）；存量 fallback 在白名单。
    if BOARD_DIR.is_dir():
        for p in sorted(BOARD_DIR.glob("*.ts")):
            if p.name in BOARD_FRAME_BASELINE:
                continue
            try:
                lines = p.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                continue
            rel = p.relative_to(ROOT).as_posix()
            in_fn = False
            for i, raw in enumerate(lines, start=1):
                if EXEMPT in raw:
                    continue
                if BOARD_FRAME_FN.search(raw):
                    in_fn = True
                    continue
                if in_fn and raw.strip().startswith("}"):
                    in_fn = False
                if in_fn and BOARD_FRAME_FIELD.search(raw):
                    findings.append(("FRAME-FB", rel, i, raw.strip()[:140], "board.frameFrom* 含游戏字段，应写沙盘 adapt"))

    # TASK-113：沙盘 adapt 体检（只提示）。导出 adapt 就该有 live + replay，且是同步纯函数。
    hints: list[tuple[str, str, int, str]] = []
    if GAMES.is_dir():
        for p in sorted(GAMES.glob("*/sandbox/*.js")):
            try:
                src = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            m = ADAPT_DECL.search(src)
            if not m:
                continue
            rel = p.relative_to(ROOT).as_posix()
            ln = src[: m.start()].count("\n") + 1
            # 从 adapt 声明处做花括号配平，切出对象体
            depth, end = 0, len(src)
            for j in range(m.end() - 1, len(src)):
                if src[j] == "{":
                    depth += 1
                elif src[j] == "}":
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            body = src[m.start(): end + 1]
            keys = set(ADAPT_KEY.findall(body))
            for missing in ("live", "replay"):
                if missing not in keys:
                    hints.append(("ADAPT-MISS", rel, ln, f"导出 adapt 但缺 {missing}（另一条通道会回落 board）"))
            for hit in ADAPT_SIDE_EFFECT.finditer(body):
                hln = ln + body[: hit.start()].count("\n")
                hints.append(("ADAPT-SE", rel, hln, f"adapt 里出现 {hit.group(0)}，契约要求同步纯函数"))

    uniq, seen = [], set()
    for f in findings:
        key = (f[0], f[1], f[2])
        if key not in seen:
            seen.add(key)
            uniq.append(f)

    for h in hints:
        print(f"提示 {h[0]:<10} {h[1]}:{h[2]}  {h[3]}")
    if hints:
        print(f"（{len(hints)} 条提示不算违规，不改退出码）")

    if not uniq:
        print(f"OK 平台层干净（扫描 {len(slugs)} 个游戏包 / {len(list(iter_platform_files()))} 个平台文件）")
        return 0

    by_rule: dict[str, int] = {}
    for rule, rel, ln, text, why in uniq:
        by_rule[rule] = by_rule.get(rule, 0) + 1
        print(f"{rule:<8} {rel}:{ln}  {text}")
    print()
    print("按规则统计：" + "  ".join(f"{k}={v}" for k, v in sorted(by_rule.items())))
    print(f"共 {len(uniq)} 处平台/游戏耦合。规范见 GAME-DEV.md「平台插槽与沙盘归属（硬约束）」。")
    return 0 if args.report else 1


if __name__ == "__main__":
    sys.exit(main())
