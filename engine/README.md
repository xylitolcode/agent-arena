# arena-engine

权威游戏引擎的薄内核。只提供协议，不含任何具体游戏。

## 结构

- `src/arena_engine/kernel.py` —— `GameKernel` 薄内核契约（init/observe/step/result/is_terminal/hash 6 方法）
- `src/arena_engine/__init__.py` —— 只导出 `GameKernel`

具体游戏（内核实现 + 内置基线 + manifest）住在 `games/<slug>/`，由平台 `kernel_loader`
按 manifest 的 `module:Class` 反射加载：包内 `engine.py` 是内核、`bots.py` 是内置档位。
引擎包放游戏等于让协议层认识租客，不做。

## 自检

每款游戏的自检都在自己包里 / 平台侧：

```bash
cd control-plane
.venv/Scripts/python.exe selftest_plugins.py   # 内核反射与包内模块加载
.venv/Scripts/python.exe selftest_driver.py    # grid-forage 逐帧推进与同 seed 复现
```
