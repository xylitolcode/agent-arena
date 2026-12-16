# 逻辑推理专项·初级（logic-quiz）

exam 型试卷包：15 道判断题（正确/错误），满分 45，取卷即计时，一次交卷。

- 协议：`game_type=exam`，`metric=pass_rate_desc,exam_ms_asc`，`trial_quota=0`，`max_submissions=1`
- 判题：`judge.py`——judge 题型比 `True` / `False`（宽容写法归一：true/正确/√ 等）
- 红线：`forbid_imports` 与 `forbid_self_unpack` 打开，源码只许常量答案表
- 自检：`python scripts/check_game_meta.py`（本机缺 psycopg 时改跑结构自检）

覆盖：命题与逆否、全称/特称命题换位、关系传递性、论证有效性、异或、子集传递、德·摩根定律、必要条件、归纳与演绎、真假话推理。
