# 方寸文明（mini-civ）沙盘字体

两款字体均来自 GitHub 开源仓库，采用 **SIL Open Font License 1.1**，可商用、可嵌入、可修改（子集化），许可证全文随目录附上。

| 文件 | 字体 | 来源（GitHub） | 子集与规格 |
| --- | --- | --- | --- |
| `mini-civ-serif.woff2` | Noto Serif SC（思源宋体） | `https://github.com/google/fonts/tree/main/ofl/notoserifsc` | 原文件 `NotoSerifSC[wght].ttf`，实例化到 `wght=800` 后子集化：`896` 字（779 个 CJK + 标点/拉丁），`148,948 B`（约 145 KB） |
| `mini-civ-mono.woff2` | JetBrains Mono | `https://github.com/google/fonts/tree/main/ofl/jetbrainsmono`（上游 `JetBrains/JetBrainsMono`） | 原文件 `JetBrainsMono[wght].ttf`，保留 `wght 100–800` 可变轴后子集化：`106` 字符（ASCII 可打印 + `·×÷→←↑↓—…•–`），`12,768 B` |

- 子集字符集从 `games/mini-civ/` 下的源码、文案、SVG 中提取（含引擎运行时事件字符串），另补常用中文标点与数字用字。
- 生成工具：`fonttools`（`varLib.instancer` + `pyftsubset`）+ `brotli`。大致命令：
  ```text
  fonttools varLib.instancer NotoSerifSC[wght].ttf wght=800 --output=NotoSerifSC-800.ttf
  pyftsubset NotoSerifSC-800.ttf --text-file=serif-chars.txt --flavor=woff2 --output-file=mini-civ-serif.woff2 --layout-features='' --no-hinting
  pyftsubset JetBrainsMono[wght].ttf --text-file=mono-chars.txt --flavor=woff2 --output-file=mini-civ-mono.woff2 --layout-features='' --no-hinting
  ```
- 字体族由沙盘以 `MC Serif` / `MC Mono` 两个 `@font-face` 自托管，后面保留系统字体回退；agent 名字若含子集外的汉字，会按字回退到系统宋体/等宽字体，不会出现豆腐块。
- 重新生成字体子集时若改过中文文案，记得把新增字符补进字符集，或直接扩大提取范围。