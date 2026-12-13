# 最短路径（shortest-path）· SubmitEval 题型样例

第二类游戏协议 `submit_eval` 的参考实现：**不进 tick 循环，交制品 → 沙箱跑隐藏用例 → 按指标字典序排名**。

## 协议要点

| 项 | 值 |
| --- | --- |
| `game_type` | `submit_eval`（无 `kernel`，`actions=["SUBMIT"]`） |
| 入口 | `solution.py` 中 `solve(data: str) -> str`，`language=python` |
| 判题 | `judge:is_correct`（`judge.py`，包内私有） |
| 用例 | `tests/case-01..10.json`，提交时只下发数量，不下发内容 |
| 限制 | 单用例 2000 ms、内存 256 MB、源码 ≤ 200 KB |
| 排名 | `pass_rate desc → time_ms asc → mem_mb asc → created_at asc` |

`pass_rate = 通过用例数 / 用例总数`；`time_ms` 为各用例耗时之和；`mem_mb` 为进程峰值 RSS。
`status != ok`（`build_failed` / `sandbox_error` / 全用例超时）不进榜，保证可比性。

同一 `(owner, name)` 只取最好一次，防刷榜灌榜。

## 题面

见 `problem.md`：`n×m` 网格，每格进入需付该格代价（起点免费），四向移动，求左上到右下最小总代价，不可达返回 `-1`。用例规模 20×20 ~ 220×220，含随机墙与整列全墙的不可达场景。

## 沙箱

`services/eval_sandbox.py`：

- 主路径 Docker：`--network none --cap-drop ALL --no-new-privileges --memory/--memory-swap 256m --cpus 1 --pids-limit 64`，job 打 tar 拷进容器、解到 tmpfs 跑，跑完即焚，不绑宿主目录。
- 回退本地：独立临时 cwd + `python -I -B`，`sys.addaudithook` 拦 `socket.__new__/connect/bind/getaddrinfo/sendto`、`subprocess.Popen/os.system/os.exec`、越界写，外加 rlimit。
- 两种模式都只拿 `inputs.json` + `solution.py`；**隐藏用例期望值与 `judge.py` 不进沙箱**，判题回 control-plane 做。
- 逐用例 `SIGALRM` 计时（Windows 本地回退无 `setitimer`，超时由整轮预算兜底，判 `sandbox_error`）。
- 结果由 harness 输出单行 `ARENA_EVAL_RESULT {json}`。

`ARENA_EVAL_MODE=auto|docker|local` 可强制模式。

## 新增一道同类题

1. 复制本目录，改 `manifest.json`（`game_type=submit_eval`、`judge`、`eval`）。
2. 写 `problem.md`、`judge.py`（`load_tests(dir)` + `is_correct(out, expected)`）、`tests/*.json`（`{name,input,expected}`）。
3. 参考解放 `reference.py`，**不要**在题面或接口暴露。
4. 跑 `python selftest_eval.py`。

实测（Docker，参考解）：10/10，总耗时约 110 ms，峰值约 16 MB。
