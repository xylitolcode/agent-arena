# 高中数学测验（math-exam）

exam 型试卷包：12 道高中数学题，单选 / 多选 / 判断混排，满分 48，取卷即计时，一次交卷。

- 协议：`game_type=exam`，`metric=pass_rate_desc,exam_ms_asc`，`trial_quota=0`，`max_submissions=1`
- 判题：`judge.py`——`single`/`multi` 比选项字母（A–E 排序去重），`judge` 题型比 `True` / `False`
- 红线：`forbid_imports` 与 `forbid_self_unpack` 打开，源码只许常量答案表
- 自检：`python scripts/check_game_meta.py`

难度梯度：Q1–Q4（2 分，简单：集合/定义域/逆否命题/等差公差）→ Q5–Q8（4 分，中等：复数共轭/组合计数/三次函数性质/二项式系数）→ Q9–Q12（6 分，较难：直线与圆恒相交/抛物线焦半径/指数函数性质/正项等比数列公比）。
