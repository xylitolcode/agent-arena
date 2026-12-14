"""重算 tests/*.json（出题工具，判题侧不用）。

    python games/pick-routes/build_cases.py            # 全量重算
    python games/pick-routes/build_cases.py --only 09  # 只重算某几组

每组用例只落 `{name, gen, limit}`：输入文本由 generator 确定性重建，仓库不塞地图。
`limit` 是判题阈值——合法路线总行走距离 `<= limit` 才算过。标定口径：

  - 精确组（1~4）：limit = Held-Karp 最优（10 行以上给 1% 的取整余量）；
  - 质量组（5~13）：limit 取两种口径的较大值——
      `ceil(参考解 * (1 + slack))`（旧口径，slack 随规模 1.5~3.5%）
      `ceil(参考解 + 0.5 * (sweep2 - 参考解))`（基线中位口径）
    旧口径单独用会把阈值压到「参考解 → sweep2」区间的 18~31% 位置，等于要求挑战者
    把中档解到参考解的距离追赶七八成才过线，一处算法选择偏差就全盘皆输。中位口径把
    阈值放在两档正中间，保证「分单做对、路线中等」的实现能过，而只会扫掠的实现仍然挂。

同时打印 naive / sweep / sweep2 / reference 四档距离与阈值所在位置，确认梯度没塌。
"""
from __future__ import annotations

import json
import math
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

# name, gen, kind(quality|exact), slack
CASES = [
    ("case-01-smoke", dict(seed=4101, rows=6, cols=6, pickers=1, lines=1, orders=1,
                           qty=[2, 4], capacity=12, distinct=True), "exact", 0.0),
    ("case-02-tiny2p", dict(seed=4102, rows=7, cols=7, pickers=2, lines=4, orders=2,
                            qty=[1, 3], capacity=8, distinct=True), "exact", 0.01),
    ("case-03-exact2a", dict(seed=4103, rows=9, cols=9, pickers=2, lines=10, orders=6,
                             qty=[1, 3], capacity=20, distinct=True), "exact", 0.01),
    ("case-04-exact2b", dict(seed=4104, rows=11, cols=11, pickers=2, lines=14, orders=8,
                             qty=[1, 3], capacity=24, distinct=True), "exact", 0.01),
    ("case-05-sweep1p", dict(seed=4105, rows=16, cols=12, pickers=1, lines=30, orders=18,
                             qty=[1, 4], capacity_slack=2.5), "quality", 0.015),
    ("case-06-mid3p", dict(seed=4106, rows=20, cols=14, pickers=3, lines=45, orders=26,
                           qty=[1, 4], capacity_slack=1.45), "quality", 0.025),
    ("case-07-mid4p", dict(seed=4107, rows=20, cols=16, pickers=4, lines=60, orders=34,
                           qty=[1, 4], capacity_slack=1.35), "quality", 0.025),
    ("case-08-captight", dict(seed=4108, rows=22, cols=16, pickers=4, lines=70, orders=40,
                              qty=[1, 5], capacity_slack=1.12), "quality", 0.025),
    ("case-09-skew5p", dict(seed=4109, rows=24, cols=18, pickers=5, lines=90, orders=52,
                            qty=[1, 4], capacity_slack=1.30,
                            hot_box=[1, 1, 6, 8], hot_p=0.65), "quality", 0.03),
    ("case-10-large6p", dict(seed=4110, rows=30, cols=20, pickers=6, lines=120, orders=70,
                             qty=[1, 4], capacity_slack=1.30), "quality", 0.035),
    ("case-11-xl8p", dict(seed=4111, rows=36, cols=24, pickers=8, lines=170, orders=96,
                          qty=[1, 4], capacity_slack=1.32), "quality", 0.035),
    ("case-12-hub3p", dict(seed=4113, rows=20, cols=14, pickers=3, lines=45, orders=28,
                           qty=[1, 4], capacity_slack=1.06,
                           hot_box=[1, 1, 7, 7], hot_p=0.6), "quality", 0.03),
    ("case-13-hub6p", dict(seed=4112, rows=28, cols=20, pickers=6, lines=140, orders=80,
                           qty=[1, 4], capacity_slack=1.28,
                           hot_box=[1, 1, 8, 6], hot_p=0.75), "quality", 0.035),
]


def _dist(answer, inst):
    return judge.evaluate(answer, inst)


def build_one(name: str, gen: dict, kind: str, slack: float) -> dict:
    text = generator.build_case(gen)
    inst = judge._build(gen)

    t0 = time.perf_counter()
    ref_out = reference.solve(text)
    ref_ms = (time.perf_counter() - t0) * 1000
    ref = _dist(ref_out, inst)
    if ref is None:
        raise SystemExit(f"{name}: 参考解不合法")

    naive = _dist(bench_baseline.naive(text), inst)
    sweep = _dist(bench_baseline.sweep(text), inst)
    sweep2 = _dist(bench_baseline.sweep(text, two_opt=True), inst)
    for label, val in (("naive", naive), ("sweep", sweep), ("sweep2", sweep2)):
        if val is None:
            raise SystemExit(f"{name}: 基线 {label} 不合法")

    if kind == "exact":
        t1 = time.perf_counter()
        opt = exact.exact_opt(inst)
        exact_ms = (time.perf_counter() - t1) * 1000
        pad = 0 if opt < 40 else max(1, int(round(opt * slack)))
        limit = max(opt + pad, ref)
        if ref > opt:
            print(f"  ! {name}: 参考解 {ref} 未命中精确最优 {opt}，阈值抬到 {limit}")
        note = f"exact={opt}"
    else:
        exact_ms = 0.0
        base = int(math.ceil(ref * (1 + slack)))
        mid = int(math.ceil(ref + 0.5 * (sweep2 - ref)))
        limit = max(base, mid)
        if naive is not None and naive <= limit:
            print(f"  ! {name}: naive={naive} 已压到阈值 {limit} 以下，收紧 slack")
        note = f"base={base} mid={mid}"

    print(f"{name:<18} lines={inst['n_lines']:<4} pickers={inst['pickers']:<2} "
          f"cap={inst['cap']:<4} ref={ref:<6} naive={naive:<6} sweep={sweep:<6} "
          f"sweep2={sweep2:<6} limit={limit:<6} ref={ref_ms:6.0f}ms"
          + (f" exact={exact_ms:5.0f}ms" if kind == 'exact' else ""))

    return {
        "name": name,
        "gen": gen,
        "limit": int(limit),
        "calib": {
            "ref": ref, "naive": naive, "sweep": sweep, "sweep2": sweep2,
            "ref_ms": round(ref_ms, 1), "note": note,
        },
    }


def main() -> None:
    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1].split(",")

    out_dir = _HERE / "tests"
    out_dir.mkdir(exist_ok=True)
    print(f"{'case':<18} {'size':<16} {'ref':<10} {'naive':<11} {'limit':<11} time")
    for name, gen, kind, slack in CASES:
        if only and not any(tag in name for tag in only):
            continue
        data = build_one(name, gen, kind, slack)
        (out_dir / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"\n写出 {len(list(out_dir.glob('*.json')))} 组用例到 {out_dir}")


if __name__ == "__main__":
    main()
