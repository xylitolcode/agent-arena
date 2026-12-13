import { gridForagePlugin } from './grid-forage'
import { registerGame } from './registry'

// 注册所有内置游戏插件。新增游戏在此追加一行即可，平台壳不动。
registerGame(gridForagePlugin)
