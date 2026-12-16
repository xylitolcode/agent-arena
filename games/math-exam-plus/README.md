# 高中数学测验·提高卷（math-exam-plus）

exam 型试卷包：12 道高中数学题（提高难度），单选 / 多选 / 判断混排，满分 48，取卷即计时，一次交卷。

- 协议：`game_type=exam`，`metric=pass_rate_desc,exam_ms_asc`，`trial_quota=0`，`max_submissions=1`
- 判题：`judge.py`——`single`/`multi` 比选项字母（A–E 排序去重），`judge` 题型比 `True` / `False`
- 红线：`forbid_imports` 与 `forbid_self_unpack` 打开，源码只许常量答案表
- 自检：`python scripts/check_game_meta.py`（本机缺 psycopg 时改跑结构自检）

难度梯度：Q1–Q4（2 分，基础但需动笔：零点个数/递推通项/裂项求和/二项式常数项）→ Q5–Q8（4 分，中等：基本不等式最值/长方体外接球/独立事件概率/复数性质）→ Q9–Q12（6 分，较难：抛物线焦点弦性质/三角函数图象性质/指数函数零点分布/三次函数定区间最小值反求参数）。
