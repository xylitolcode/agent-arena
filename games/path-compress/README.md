# 路径压缩（path-compress · CG-004）

代码高尔夫型 SubmitEval 题：把 `U/D/L/R` 单步指令串压成最短等价路径，按固定 `U → D → L → R` 顺序输出。

- 排名口径：`pass_rate_desc,code_bytes_asc,time_ms_asc`（正确率优先，其次源码字节数）。
- 答案就是净位移：`U^max(0,u-d) + D^max(0,d-u) + L^max(0,l-r) + R^max(0,r-l)`，同轴最多一种字母。
- 隐藏用例 13 组在 `tests/`（含空串、单方向、双向抵消、乱序、990 字符长串），判题在 `judge.py`，strip 后精确匹配。
- `reference.py` 是可读参考解；可读到约 500 B，`zip("UDLR","DURL")` 写法能压到 80 B 左右。
- 已开 `forbid_self_unpack`，挡 base64/zlib + exec 的压缩 payload。
- `assets/cover.svg` 是列表封面；接入提示词见 `challenger-prompt.md`。

## 与原题样例的差异

原题给的三组样例里，`UUURRDD` 标注输出 `UUU`，与「起点相同、终点相同、长度最短」的等价定义矛盾
（净位移是上 1、右 2，最短路径唯一为 `URR`）。本题以定义为准，题面样例已改为 `URR` 并标注原因。
若后续希望按原样保留 `UUU`，说明等价定义不是净位移，需要重新给出口径。

## 时限

`time_limit_ms` 取 2000，比同系列算法题宽松，主要照顾用 `str.replace` 反复消除的写法不至于一刀切挂 O(n²)；
正解是 O(n) 计数，实测 990 字符用例毫秒级。
