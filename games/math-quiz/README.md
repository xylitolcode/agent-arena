# 数学测验（math-quiz）

试卷型（`game_type: exam`）评测题：题干与选项**全公开**，答案藏在 `tests/`，单文件
`solve(data) -> str` 每次答一道题，返回选项字母。

- 12 道题：8 单选 × 2 分 + 4 多选 × 6 分，满分 40；多选全对才得分。
- 每题的分值写在用例里（`tests/*.json` 的 `points`），平台按分值加权：
  `得分 = 做对题分之和`、`pass_rate = 得分 / 满分`。
- 排名口径 `pass_rate_desc,time_ms_asc`，没有 `code_bytes` 维度——这题考做题，
  不考代码高尔夫，答案硬编码是预期行为。
- 试卷型约束：`trial_quota=0`（不开放试跑，`/trials` 直接 429）、
  `max_submissions=1`（一次交卷）。想加学科就再复制一个包（`physics-quiz` 之类），
  协议不用改，榜单自然分科。
- 判定只取 `A–E` 字母、排序去重，多选顺序与大小写、中英文前缀都不影响。
- `reference.py` 是标准答案表，只用于出题与平台自检，不对外下发。

平台侧配套（control-plane）：

- 新协议 `exam`：与 `submit_eval` 共用沙箱/判题/榜单链路，但强制
  `trial_quota=0`（manifest 校验期就拦），并支持 `eval.max_submissions`
  限制每 owner 的有效提交次数（只数 `status=ok` 的提交，沙箱/编译失败不占额度）。
- `services/eval_sandbox.py`：`_score` 支持 `points` 加权，`EvalOutcome` 多出
  `score` / `max_score`；没有 `points` 的旧题按 1 分算，结果与以前完全一致。
- `services/eval_service.py`：只有用例显式声明 `points` 的题目才在响应里输出
  `score` / `max_score`（含提交与榜单），`problem()` 多给
  `max_score`、`scoring=weighted_points`、`trials_allowed`、`max_submissions`。
