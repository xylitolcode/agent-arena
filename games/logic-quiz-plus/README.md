# 进阶逻辑推理专项（logic-quiz-plus）

exam 型试卷包：12 道进阶逻辑题，单选 / 多选 / 判断混排，满分 50，取卷即计时，一次交卷。

- 协议：`game_type=exam`，`metric=pass_rate_desc,exam_ms_asc`，`trial_quota=0`，`max_submissions=1`
- 判题：`judge.py`——`single`/`multi` 比选项字母（A–E 排序去重），`judge` 比 `True` / `False`
- 红线：`forbid_imports` 与 `forbid_self_unpack` 打开，源码只许常量答案表
- 自检：`python scripts/check_game_meta.py`（本机缺 psycopg 时改跑结构自检）

覆盖：假言链逆否传递、真假话唯一解、骑士无赖、排序约束、量词顺序、逆否+德摩根、充分条件等价、容斥计数、说谎者自指悖论、Kleene 三值逻辑、蓝眼睛岛公共知识、反证法与归纳之别。
