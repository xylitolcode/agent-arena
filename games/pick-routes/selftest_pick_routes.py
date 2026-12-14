"""pick-routes 自检（纯标准库，不用起 PG / 不用 control-plane venv）。

    python games/pick-routes/selftest_pick_routes.py

覆盖：生成器可复现与布局合法、判题的四项硬校验、参考解全过、朴素解该挂、
精确解与阈值一致、插件元数据齐全。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import bench_baseline  # noqa: E402
import exact  # noqa: E402
import generator  # noqa: E402
import judge  # noqa: E402
import reference  # noqa: E402

PKG = _HERE


def _cases() -> list[dict]:
    return judge.load_tests(str(PKG / "tests"))


# ---------------------------------------------------------------- 生成器

def test_generator_reproducible() -> None:
    gen = dict(seed=777, rows=12, cols=10, pickers=2, lines=9, orders=5,
               qty=[1, 3], capacity_slack=1.4)
    a = generator.build_case(gen)
    b = generator.build_case(gen)
    assert a == b, "同一 gen 生成结果不一致"
    c = generator.build_case(dict(gen, seed=778))
    assert a != c, "换 seed 结果应不同"

    lines = a.strip().splitlines()
    rows, cols, pickers, cap = (int(x) for x in lines[0].split()[1:])
    grid = lines[1:1 + rows]
    assert len(grid) == rows and all(len(row) == cols for row in grid)
    depot = lines[1 + rows].split()
    assert grid[int(depot[1])][int(depot[2])] == ".", "打包区必须在通道上"

    m = int(lines[2 + rows].split()[1])
    body = lines[3 + rows:3 + rows + m]
    assert len(body) == m
    for row in body:
        oid, r, c, q = (int(x) for x in row.split())
        assert grid[r][c] == ".", "取货位必须在通道上"
        assert q >= 1


def test_layout_connected() -> None:
    """取货位和打包区必须互相可达，否则实例无解。"""
    gen = dict(seed=41, rows=14, cols=12, pickers=3, lines=12, orders=7, qty=[1, 2])
    inst = judge._build(gen)
    D = inst["D"]
    for row in D:
        for v in row:
            assert v < judge.BIG, "实例里有不可达的取货位"


# ---------------------------------------------------------------- 判题校验

def _first_case():
    cases = _cases()
    return cases[0], json.loads(cases[0]["expected"])


def _pick_case(name: str):
    cases = {c["name"]: c for c in _cases()}
    case = cases[name]
    return case, json.loads(case["expected"])


def test_judge_rejects_invalid() -> None:
    case, spec = _pick_case("case-06-mid3p")
    inst = judge._instance(spec["gen"])
    n = inst["n_lines"]
    pickers = inst["pickers"]
    assert pickers == 3 and n > 10
    good = reference.solve(case["input"])
    assert judge.evaluate(good, inst) is not None, "参考解应合法"

    bad_inputs = [
        "",                                   # 空
        "abc",                                # 非数字
        "0 1 2",                              # 行数不对（1 行 vs 3 行）
        f"{n} {n + 1} {n + 2}",               # 越界
        "0 0 1",                              # 重复
        "0 1 2 3",                            # 只有 1 行，且行号超量
        "- - 0",                              # 行数对但覆盖不全
    ]
    for bad in bad_inputs:
        assert judge.evaluate(bad, inst) is None, f"应判非法: {bad!r}"

    # 丢掉一个行号
    toks = [t for t in good.split() if t != "-"]
    if len(toks) == n and n > 1:
        lines = good.strip().splitlines()
        last = lines[-1].split()
        lines[-1] = " ".join(last[:-1]) if len(last) > 1 else "-"
        assert judge.evaluate("\n".join(lines), inst) is None

    assert judge.is_correct("", case["expected"]) is False
    assert judge.is_correct("完全不是路线", case["expected"]) is False
    assert judge.is_correct(None, case["expected"]) is False
    assert judge.is_correct(good, "not json") is False


def test_judge_rejects_capacity_and_split() -> None:
    """容量与订单完整性分开验：其它条件都满足，只坏一条。"""
    # --- 容量：把全部行号压进第一辆车（其余空车），覆盖完整但必超容
    case, spec = _pick_case("case-08-captight")
    inst = judge._instance(spec["gen"])
    n, pickers = inst["n_lines"], inst["pickers"]
    plan = [" ".join(str(i) for i in range(n))] + ["-"] * (pickers - 1)
    assert judge.evaluate("\n".join(plan), inst) is None, "超容必须判错"

    # --- 拆单：参考解合法，只把某个多行订单的一行挪到另一辆车
    case, spec = _pick_case("case-06-mid3p")
    inst = judge._instance(spec["gen"])
    cap = inst["cap"]
    good = reference.solve(case["input"])
    routes = [ln.split() for ln in good.strip().splitlines()]

    oid = inst["oid"]
    pos_in_route = {}
    for p, toks in enumerate(routes):
        for t in toks:
            if t != "-":
                pos_in_route[int(t)] = p
    loads = [sum(inst["qty"][int(t)] for t in toks if t != "-") for toks in routes]

    moved = False
    for i in range(len(oid)):
        if moved:
            break
        for j in range(i + 1, len(oid)):
            if oid[i] != oid[j]:
                continue
            a = pos_in_route[i]
            for b in range(len(routes)):
                if b == a:
                    continue
                if loads[b] + inst["qty"][j] > cap:
                    continue
                routes[a] = [t for t in routes[a] if int(t) != j]
                if not routes[a]:
                    routes[a] = ["-"]
                routes[b] = [t for t in routes[b] if t != "-"] + [str(j)]
                loads[b] += inst["qty"][j]
                moved = True
                break
            if moved:
                break
    assert moved, "没有找到可移动的同单多行"
    out = "\n".join(" ".join(toks) for toks in routes) + "\n"
    assert judge.evaluate(out, inst) is None, "拆单必须判错"


def test_judge_rejects_long_detour() -> None:
    """合法但绕远的路线：距离超阈值应判错。"""
    cases = {c["name"]: c for c in _cases()}
    case = cases["case-06-mid3p"]
    spec = json.loads(case["expected"])
    inst = judge._instance(spec["gen"])
    good = reference.solve(case["input"])
    assert judge.is_correct(good, case["expected"]) is True

    lines = good.strip().splitlines()
    scrambled = []
    for ln in lines:
        toks = ln.split()
        scrambled.append(" ".join(sorted(toks, key=int)) if toks != ["-"] else "-")
    bad = "\n".join(scrambled) + "\n"
    dist = judge.evaluate(bad, inst)
    assert dist is not None, "换成行号顺序仍然合法"
    assert dist > spec["limit"], f"行号顺序解应超阈值（{dist} vs {spec['limit']}）"
    assert judge.is_correct(bad, case["expected"]) is False, "绕远必须判错"


# ---------------------------------------------------------------- 参考解与阈值

def test_reference_passes_all() -> None:
    cases = _cases()
    assert len(cases) >= 12, f"用例数不应少于 12 组，实际 {len(cases)}"
    names = [c["name"] for c in cases]
    assert len(set(names)) == len(names)

    slowest = 0.0
    for c in cases:
        t0 = time.perf_counter()
        out = reference.solve(c["input"])
        dt = (time.perf_counter() - t0) * 1000
        slowest = max(slowest, dt)
        assert judge.is_correct(out, c["expected"]) is True, f"{c['name']} 参考解未过"
        assert dt < 1500, f"{c['name']} 参考解 {dt:.0f}ms，离 2000ms 上限太近"
    print(f"  reference 最慢用例 {slowest:.0f}ms")


def test_naive_fails_quality() -> None:
    cases = _cases()
    passed = 0
    for c in cases:
        out = bench_baseline.naive(c["input"])
        passed += bool(judge.is_correct(out, c["expected"]))
    assert passed <= 4, f"朴素解过了 {passed} 组，质量门槛太松"
    print(f"  naive 通过 {passed}/{len(cases)}")


def test_exact_cases_tight() -> None:
    cases = {c["name"]: c for c in _cases()}
    for name in ("case-03-exact2a", "case-04-exact2b"):
        case = cases[name]
        spec = json.loads(case["expected"])
        inst = judge._instance(spec["gen"])
        opt = exact.exact_opt(inst)
        ref = judge.evaluate(reference.solve(case["input"]), inst)
        assert ref == opt, f"{name}: 参考解 {ref} != 精确最优 {opt}"
        assert opt <= spec["limit"] <= opt + max(1, int(opt * 0.02)), \
            f"{name}: 阈值 {spec['limit']} 与最优 {opt} 差太远"
    print("  exact 用例：参考解命中精确最优")


# ---------------------------------------------------------------- 插件元数据

def test_manifest() -> None:
    data = json.loads((PKG / "manifest.json").read_text(encoding="utf-8"))
    assert data["slug"] == PKG.name
    be = data["backend"]
    assert be["game_type"] == "submit_eval" and be["kernel"] == ""
    assert be["judge"] == "judge:is_correct"
    assert be["eval"]["tests"] == "tests" and be["eval"]["statement"] == "problem.md"
    assert be["eval"]["time_limit_ms"] == 2000 and be["eval"]["memory_limit_mb"] == 256
    assert 1 <= be["difficulty_stars"] <= 5 and be["time_limit_s"] >= 1
    assert be["challenger_prompt"] and (PKG / be["challenger_prompt"]).is_file()
    assert (PKG / data["frontend"]["cover"]).is_file()
    assert (PKG / be["eval"]["statement"]).is_file()

    prompt = (PKG / be["challenger_prompt"]).read_text(encoding="utf-8")
    # 游戏包只讲游戏：连接信息、/api/ 路径、Bearer 由平台渲染时注入，包里出现即越界
    for bad in ("{{base_url}}", "/api/", "Bearer ", "curl "):
        assert bad not in prompt, f"游戏包提示词混入平台接口内容：{bad}"
    assert "pass_rate" in prompt

    try:
        from control_plane.plugins.manifest import GameManifest
    except Exception:  # 没装 control-plane 依赖时跳过 pydantic 校验
        return
    m = GameManifest(**data)
    assert m.backend.eval.trial_quota >= 1


def main() -> None:
    test_generator_reproducible()
    test_layout_connected()
    test_judge_rejects_invalid()
    test_judge_rejects_capacity_and_split()
    test_judge_rejects_long_detour()
    test_reference_passes_all()
    test_naive_fails_quality()
    test_exact_cases_tight()
    test_manifest()
    print("selftest_pick_routes: all green")


if __name__ == "__main__":
    main()
