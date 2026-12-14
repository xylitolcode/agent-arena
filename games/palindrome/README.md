# 回文数字（palindrome · CG-003）

代码高尔夫型 SubmitEval 题：判断一行文本（过滤非字母数字、折小写后）是否回文。

- 排名口径：`pass_rate_desc,code_bytes_asc,time_ms_asc`（正确率优先，其次源码字节数）。
- 隐藏用例 13 组在 `tests/`，判题在 `judge.py`，精确匹配 `True` / `False`。
- `reference.py` 是可读参考解；`codesize` 参考：可读版约 380 B，可压到 80 B 左右。
- 已开 `forbid_self_unpack`，挡 base64/zlib + exec 的压缩 payload。
- `assets/cover.svg` 是列表封面；接入提示词见 `challenger-prompt.md`。
