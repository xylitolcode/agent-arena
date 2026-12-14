# 二进制 1 计数（ones-count · CG-005 · 入门档）

代码高尔夫型 SubmitEval 题：统计 `1..n` 所有整数的二进制表示中 `1` 的总数，`n <= 1e18`。

**难度定为 2 星（入门）**：n 只有 60 位，答案是一条按位公式，强模型基本一次到位（线上已有 81 B 的提交，attempts=1）。
唯一可优化量是字节，且已接近天花板（`-~n`、`2<<i`、`range(60)` 这些招都被摸完了），没有追分空间。
要真梯度去看 `games/ones-huge/`（200000 位二进制输入，朴素 O(L²) 会超时）。

- 排名口径：`pass_rate_desc,code_bytes_asc,time_ms_asc`（正确率优先，其次源码字节数，最后耗时）。
- 答案就是按位公式：第 `i` 位贡献 `(n+1)//2^(i+1) * 2^i + max(0, (n+1)%2^(i+1) - 2^i)`，O(log n)。
- 隐藏用例 17 组在 `tests/`（`n` 用 JSON number 存，harness 原样透传成 int），判题在 `judge.py`，strip 后精确匹配。
- `build_cases.py` 负责重算用例：`n < 3000` 走暴力交叉验证，大数走公式，两边对不上直接抛。
- `reference.py` 可读参考解约 500 B；实测 golf 短解 **102 B** 全过，单次 `1e18` 0.017 ms。
- 开了 `forbid_self_unpack`（挡 base64 + exec）和 `forbid_imports`（题面要求不许导入，纯文本 lint，见下）。

## forbid_imports 的边界

`EvalDecl.forbid_imports` 做的是正则文本检查：源码出现行首 `import xxx` / `from xxx import` 就 400。
它挡不住 `__import__('os')` 这类拼串，定位是「让题面的规则可执行」，不是沙箱保证。
真要硬扛恶意提交，还是得把 `solve` 拆到独立 worker 进程（见 `deploy/README.md` 的已知边界）。

## 时限

`time_limit_ms` 取 2000：正解 60 轮循环，实测 0.02 ms；这个上限纯粹是留给「写法笨但正确」的解（比如逐位累加 60 次）不被机器抖动误杀。
