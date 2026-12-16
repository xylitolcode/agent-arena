# 初中物理测验（physics-quiz）

exam 型试卷包：12 道初中物理题，单选 / 多选 / 判断混排，满分 48，取卷即计时，一次交卷。

- 协议：`game_type=exam`，`metric=pass_rate_desc,exam_ms_asc`，`trial_quota=0`，`max_submissions=1`
- 判题：`judge.py`——`single`/`multi` 比选项字母（A–E 排序去重），`judge` 题型比 `True` / `False`
- 红线：`forbid_imports` 与 `forbid_self_unpack` 打开，源码只许常量答案表
- 自检：`python scripts/check_game_meta.py`

加新学科就照这个包复制一份，改 `tests/`、`problem.md`、`reference.py`，协议层不用动。
