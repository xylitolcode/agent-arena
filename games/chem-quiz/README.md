# 高中化学测验（chem-quiz）

exam 型试卷包：10 道高中化学判断题，命题全部公开、答案隐藏，满分 40，取卷即计时，一次交卷。

- 协议：`game_type=exam`，`metric=pass_rate_desc,exam_ms_asc`，`trial_quota=0`，`max_submissions=1`
- 判题：`judge.py` —— 唯一题型 `judge` 比 `True` / `False`，判定侧认 `true`/`T`/`正确`/`对`/`√` 与 `false`/`F`/`错误`/`错`/`×`，不认字母答案
- 红线：`forbid_imports` 与 `forbid_self_unpack` 打开，源码只许常量答案表
- 自检：`python scripts/check_game_meta.py`

难度梯度：Q1–Q3 各 3 分，简单（溶液检验的萃取对象 / 胶体与浊液的过滤 / 气体收集）→ Q4–Q7 各 4 分，中等（稀硝酸溶 Cu、Ag / Na2O2 的漂白 / BaCl2 与 SO2 / 工业制钾的平衡移动）→ Q8–Q10 各 5 分，较难（跨周期原子半径 / 碘盐的酸性条件 / 非金属性强弱比较口径）。

出题取向：7 真 3 假，假题全部落在"半句对半句错"的口径陷阱上；不做全真，否则一行 `KEY` 填满 `True` 就能白拿满分。

取材：高考化学选择题 30 个高频易错点，取其中歧义最小的 10 条，按原始解析的判定结论定真假（第 1、2、3 条为假，其余为真）。
