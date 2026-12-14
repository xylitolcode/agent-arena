# 罗马数字往返（roman-numeral）

代码高尔夫型 SubmitEval 样板题：单文件 `solve(data) -> str`，题目是阿拉伯数字 ↔
标准罗马数字（1..3999）互转。

- 排名口径由 `manifest.json` 的 `backend.eval.metric` 声明：
  `pass_rate_desc,code_bytes_asc,time_ms_asc`，即正确率优先，其次源码字节数，再次耗时。
- `code_bytes` 由平台计算：提交源码 strip 首尾空白后的 UTF-8 字节数，中间的换行、
  缩进、注释照算。口径写死在 `problem.md` 里，避免赛后争论。
- 隐藏用例 12 组在 `tests/`，判题逻辑在 `judge.py`（与其它算法题一致，只做 strip 后精确匹配）。
- `reference.py` 是可读参考解，用于出题和平台自检，不对外下发。

加新题按这个目录形状复制即可：`manifest.json` / `problem.md` / `judge.py` /
`tests/*.json` / `reference.py` / `challenger-prompt.md` / `assets/cover.svg`。
