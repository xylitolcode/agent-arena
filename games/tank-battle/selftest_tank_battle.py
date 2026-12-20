"""坦克大战（tank-battle）内核自检：不依赖平台，直接驱动六方法。

跑法：python3 -I games/tank-battle/selftest_tank_battle.py

覆盖：种子复现 / 地图对称与连通 / 基地与出生点 / 观察与合法计划 / 同步移动 /
开火与砖墙破坏 / 子弹命中坦克/基地 / 双向对撞抵消 / 击杀与重生 / 战争迷雾与残影 /
Sudden Death / 打满判分 / 非法兜底 / 随机整局确定性收口 / 观众全局帧。
"""
from __future__ import annotations

import random
import sys
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from engine import (  # noqa: E402
    BRICK, FOREST, PLAIN, STEEL, WATER,
    Base, Ghost, Tank, TankBattle,
    _base_spawn,
)

FAIL: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


def flat(k: TankBattle, t0: Tank, t1: Tank, grid=None, bases=None, seed=1, **ruleskw):
    """平坦空地图 + 指定双坦克，方便做确定性单测。"""
    st = k.init(seed, ruleskw, 2)
    n = st.rules.size
    g = grid if grid is not None else tuple("." * n for _ in range(n))
    st = replace(st, grid=tuple(g), tanks=(t0, t1), sudden_death=False)
    if bases is not None:
        st = replace(st, bases=tuple(bases))
    return st


def move(k, st, p0, p1):
    return k.step(st, [{"action": p0}, {"action": p1}])


def main() -> int:
    k = TankBattle()

    print("[1] 开局、复现与地图生成")
    a = k.init(2026, {}, 2)
    b = k.init(2026, {}, 2)
    check("同 seed 指纹一致", k.hash(a) == k.hash(b))
    check("不同 seed 指纹不同", k.hash(a) != k.hash(k.init(2027, {}, 2)))
    n = a.rules.size
    check("13×13 地图", n == 13 and len(a.grid) == 13 and all(len(r) == 13 for r in a.grid))
    check("字符只含 . B # ~ T", set("".join(a.grid)) <= {PLAIN, BRICK, STEEL, WATER, FOREST})
    base0, base1, spawn0, spawn1 = _base_spawn(13)
    check("基地在两端中点、出生口在其内侧", base0 == (6, 11) and base1 == (6, 1)
          and spawn0 == (6, 10) and spawn1 == (6, 2), str((base0, base1, spawn0, spawn1)))
    check("双方坦克在出生口", (a.tanks[0].x, a.tanks[0].y) == spawn0
          and (a.tanks[1].x, a.tanks[1].y) == spawn1)
    check("初始 3HP / 3 命", a.tanks[0].hp == 3 and a.tanks[0].lives == 3)
    check("基地初始 6 血", a.bases[0].hp == 6 and a.bases[1].hp == 6)
    sym = all(a.grid[y][x] == a.grid[12 - y][12 - x] for y in range(13) for x in range(13))
    check("地图 180° 旋转对称", sym)
    # 连通性（砖可打穿，钢/水阻断）
    def reach(grid, s, t):
        seen = {s}; stack = [s]
        while stack:
            x, y = stack.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < 13 and 0 <= ny < 13 and (nx, ny) not in seen and grid[ny][nx] not in (STEEL, WATER):
                    seen.add((nx, ny)); stack.append((nx, ny))
        return t in seen
    check("两出生口连通", reach(a.grid, spawn0, spawn1))

    print("[2] 观察与合法计划")
    o0 = k.observe(a, 0)
    o1 = k.observe(a, 1)
    check("observe 四键", set(o0) >= {"tick", "you", "visible", "legal_actions"})
    check("双方每拍都有 42 个计划", len(o0["legal_actions"]) == 42 and len(o1["legal_actions"]) == 42,
          str((len(o0["legal_actions"]), len(o1["legal_actions"]))))
    check("计划含单步与组合", "N" in o0["legal_actions"] and "NF" in o0["legal_actions"] and "." in o0["legal_actions"])
    check("初始看不到远方敌军、无残影",
          o0["visible"]["enemy_tank"] is None and o0["visible"]["enemy_ghost"] is None)

    print("[3] 同步移动（贴脸互不动则都不动）")
    st = flat(k, Tank(0, 4, 5, "N", 3, 3, True), Tank(1, 4, 7, "S", 3, 3, True))
    st = move(k, st, "S", "N")  # 都往中间 (4,6)
    check("抢同一格：双方都不动", (st.tanks[0].x, st.tanks[0].y) == (4, 5)
          and (st.tanks[1].x, st.tanks[1].y) == (4, 7), str([(t.x, t.y) for t in st.tanks]))
    st = flat(k, Tank(0, 2, 2, "N", 3, 3, True), Tank(1, 10, 10, "S", 3, 3, True))
    st = move(k, st, "E", "W")
    check("分头移动各走 1 格", (st.tanks[0].x, st.tanks[0].y) == (3, 2)
          and (st.tanks[1].x, st.tanks[1].y) == (9, 10), str([(t.x, t.y) for t in st.tanks]))
    check("移动改变面向", st.tanks[0].dir == "E" and st.tanks[1].dir == "W")
    # 两微步移动
    st = flat(k, Tank(0, 2, 2, "N", 3, 3, True), Tank(1, 10, 10, "S", 3, 3, True))
    st = move(k, st, "EE", "..")
    check("计划 EE 走两格", st.tanks[0].x == 4, str(st.tanks[0]))

    print("[4] 开火、砖墙破坏、钢墙弹开")
    g = [list("." * 13) for _ in range(13)]
    g[4][6] = BRICK
    st = flat(k, Tank(0, 6, 5, "N", 3, 3, True), Tank(1, 10, 10, "E", 3, 3, True), grid=tuple("".join(r) for r in g))
    st = move(k, st, "F", "..")
    check("子弹打碎正前方砖墙", st.grid[4][6] == PLAIN, st.grid[4][6])
    g2 = [list("." * 13) for _ in range(13)]
    g2[4][6] = STEEL
    st = flat(k, Tank(0, 6, 5, "N", 3, 3, True), Tank(1, 10, 10, "E", 3, 3, True), grid=tuple("".join(r) for r in g2))
    st = move(k, st, "F", "..")
    check("钢墙弹开子弹（不破、无子弹残留）", st.grid[4][6] == STEEL and len(st.bullets) == 0)
    check("开火后进入装填，下一拍 F 不在合法列表", "F" not in k.observe(st, 0)["legal_actions"])

    print("[5] 子弹命中坦克 / 基地")
    st = flat(k, Tank(0, 6, 5, "N", 3, 3, True), Tank(1, 6, 4, "S", 3, 3, True))
    st = move(k, st, "F", "..")
    check("命中敌坦克 -1 HP", st.tanks[1].hp == 2, str(st.tanks[1]))
    # 基地：射程 2 格，一拍后命中
    st = flat(k, Tank(0, 6, 3, "N", 3, 3, True), Tank(1, 10, 10, "E", 3, 3, True),
              bases=(Base(0, 6, 11, 6, 6, True), Base(1, 6, 1, 1, 6, True)))
    st = move(k, st, "F", "..")  # bullet (6,3)->(6,2)
    st = move(k, st, "..", "..")  # bullet (6,2)->(6,1) 命中基地
    check("子弹命中敌方基地 -1 血并终局", st.bases[1].hp == 0 and k.is_terminal(st) and st.winner == 0,
          f"hp={st.bases[1].hp} w={st.winner} reason={st.end_reason}")
    check("拆基地终局 result 视角正确", k.result(st)["outcome"] == "win" and k.result(st)["reason"] == "base")

    print("[6] 子弹对撞抵消（同格）")
    st = flat(k, Tank(0, 6, 5, "S", 3, 3, True), Tank(1, 6, 7, "N", 3, 3, True))
    st = move(k, st, "F", "F")
    check("对向子弹同格相撞，双双消失且均不受伤",
          len(st.bullets) == 0 and st.tanks[0].hp == 3 and st.tanks[1].hp == 3,
          f"bullets={len(st.bullets)} hp={st.tanks[0].hp},{st.tanks[1].hp}")

    print("[7] 击杀、命数与重生")
    st = flat(k, Tank(0, 6, 5, "N", 3, 3, True), Tank(1, 6, 4, "S", 1, 3, True))
    st = move(k, st, "F", "..")
    check("击杀：敌坦克阵亡、命数 3->2、己方 kills+1",
          not st.tanks[1].alive and st.tanks[1].lives == 2 and st.kills[0] == 1,
          f"alive={st.tanks[1].alive} lives={st.tanks[1].lives} kills={st.kills}")
    check("阵亡方本拍无可动计划（STAY）", k.observe(st, 1)["legal_actions"] == ["STAY"])
    st = move(k, st, "..", "..")
    st = move(k, st, "..", "..")
    check("重生拍满后回到出生口、满血",
          st.tanks[1].alive and (st.tanks[1].x, st.tanks[1].y) == (6, 2) and st.tanks[1].hp == 3,
          str(st.tanks[1]))
    # 命数耗尽判负
    st = flat(k, Tank(0, 6, 5, "N", 3, 3, True), Tank(1, 6, 4, "S", 1, 1, True))
    st = move(k, st, "F", "..")
    check("最后一命耗尽 → 对方胜", k.is_terminal(st) and st.winner == 0 and st.end_reason == "lives",
          f"w={st.winner} r={st.end_reason}")

    print("[8] 战争迷雾与残影")
    st = flat(k, Tank(0, 6, 6, "N", 3, 3, True), Tank(1, 6, 9, "S", 3, 3, True))  # 距离 3
    check("曼哈顿 3（<=4）可见", k.observe(st, 0)["visible"]["enemy_tank"] is not None)
    st = flat(k, Tank(0, 6, 2, "N", 3, 3, True), Tank(1, 6, 11, "S", 3, 3, True))  # 距离 9
    check("超视野不可见", k.observe(st, 0)["visible"]["enemy_tank"] is None)
    # 林地藏身
    g = [list("." * 13) for _ in range(13)]
    g[9][6] = FOREST
    st = flat(k, Tank(0, 6, 6, "N", 3, 3, True), Tank(1, 6, 9, "S", 3, 3, True), grid=tuple("".join(r) for r in g))
    check("敌在林中（距离>1）藏身不可见", k.observe(st, 0)["visible"]["enemy_tank"] is None)
    # 砖墙挡视线
    g = [list("." * 13) for _ in range(13)]
    g[7][6] = BRICK
    st = flat(k, Tank(0, 6, 6, "N", 3, 3, True), Tank(1, 6, 9, "S", 3, 3, True), grid=tuple("".join(r) for r in g))
    check("砖墙阻断视线", k.observe(st, 0)["visible"]["enemy_tank"] is None)
    # 残影：看不见时回放最后目击
    st = flat(k, Tank(0, 6, 12, "N", 3, 3, True), Tank(1, 6, 1, "S", 3, 3, True))
    st = replace(st, ghosts=(Ghost(3, 3, "E", 5), None))
    vis = k.observe(st, 0)["visible"]
    check("看不见时给出残影（最后目击位置）",
          vis["enemy_tank"] is None and vis["enemy_ghost"] == {"x": 3, "y": 3, "dir": "E", "beat": 5},
          str(vis["enemy_ghost"]))
    # 看见时刷新残影
    st = flat(k, Tank(0, 6, 6, "N", 3, 3, True), Tank(1, 6, 9, "S", 3, 3, True))
    st = replace(st, ghosts=(Ghost(0, 0, "N", 0), None))
    st = move(k, st, "..", "..")
    check("看见后残影刷新为当前位置", st.ghosts[0] is not None and (st.ghosts[0].x, st.ghosts[0].y) == (6, 9),
          str(st.ghosts[0]))

    print("[9] Sudden Death 钢墙风化")
    g = [list("." * 13) for _ in range(13)]
    g[6][6] = STEEL
    st = flat(k, Tank(0, 2, 2, "N", 3, 3, True), Tank(1, 10, 10, "S", 3, 3, True),
              grid=tuple("".join(r) for r in g), sudden_death_beat=3)
    for _ in range(3):
        st = move(k, st, "..", "..")
    check("到点钢墙风化为砖", st.sudden_death and st.grid[6][6] == BRICK, f"sd={st.sudden_death} cell={st.grid[6][6]}")

    print("[10] 打满判分：基地血优先")
    st = flat(k, Tank(0, 2, 2, "N", 3, 3, True), Tank(1, 10, 10, "S", 3, 3, True),
              bases=(Base(0, 6, 11, 6, 6, True), Base(1, 6, 1, 3, 6, True)))
    st = replace(st, tick=st.rules.max_beats - 1, next_bid=0)
    st = move(k, st, "..", "..")
    check("打满按己方基地血判胜（红 6 > 蓝 3）",
          k.is_terminal(st) and st.winner == 0 and st.end_reason == "beats",
          f"w={st.winner} r={st.end_reason} scores={k.result(st)['scores']}")
    st = flat(k, Tank(0, 2, 2, "N", 3, 3, True), Tank(1, 10, 10, "S", 3, 3, True),
              bases=(Base(0, 6, 11, 5, 6, True), Base(1, 6, 1, 5, 6, True)))
    st = replace(st, tick=st.rules.max_beats - 1)
    st = move(k, st, "..", "..")
    check("基地血相同 → 平局", st.winner == -1, f"w={st.winner}")

    print("[11] 非法动作兜底 / 缺省不崩")
    st = flat(k, Tank(0, 2, 2, "N", 3, 3, True), Tank(1, 10, 10, "S", 3, 3, True))
    st2 = k.step(st, [{"action": "NOT_A_PLAN"}, {"action": None}])
    check("非法/空动作不崩、正常推进一拍", st2.tick == 1, str(st2.tick))
    st3 = k.step(st, [])
    check("actions 缺省不崩", st3.tick == 1)

    print("[12] 随机整局确定性收口")
    def play(seed):
        st = k.init(seed, {}, 2)
        rng = random.Random(seed)
        guard = 0
        hashes = []
        while not k.is_terminal(st) and guard < 5000:
            guard += 1
            acts = []
            for seat in (0, 1):
                legal = k.observe(st, seat)["legal_actions"]
                acts.append({"action": rng.choice(legal)})
            st = k.step(st, acts)
            hashes.append(k.hash(st))
        return st, hashes, guard
    for seed in (3, 7, 2026):
        s1, h1, g1 = play(seed)
        s2, h2, g2 = play(seed)
        check(f"seed {seed} 能收口", k.is_terminal(s1), f"reason={s1.end_reason} guard={g1}")
        check(f"seed {seed} 两次运行逐拍一致", h1 == h2)
        check(f"seed {seed} 终局结算合法", k.result(s1)["outcome"] in ("win", "loss", "draw"))

    print("[13] 观众全局帧（无迷雾）")
    st = flat(k, Tank(0, 2, 2, "N", 3, 3, True), Tank(1, 11, 11, "S", 3, 3, True))
    vis = k.spectate(st)["visible"]
    check("spectate 无迷雾、双方坦克全量",
          vis.get("spectator") is True and len(vis.get("tanks") or []) == 2
          and {t["seat"] for t in vis["tanks"]} == {0, 1})
    check("agent observe 仍遮蔽（视野外敌军不下发）",
          k.observe(st, 0)["visible"]["enemy_tank"] is None)

    print()
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
