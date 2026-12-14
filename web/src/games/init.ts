import { gomokuBoard } from './boards/gomoku' // platform-decoupling-ok: 内置 fallback 渲染器（P3 降级后仅兜底）
import { grid2dBoard } from './boards/grid2d'
import { pokerBoard } from './boards/poker'
import { doudizhuBoard } from './boards/doudizhu' // platform-decoupling-ok: 内置 fallback 渲染器（P3 降级后仅兜底）
import { laneBoard } from './boards/lane'
import { registerBoard } from './boards/registry'

// 静态注册内置 board 渲染器——【仅服务 fallback】：游戏未声明 sandbox 或沙盘加载失败时回落用。
// 新增游戏请自带 games/<slug>/sandbox/ 走动态加载，不要往这里加；此表仅作降级兜底。
registerBoard(grid2dBoard)
registerBoard(gomokuBoard)
registerBoard(pokerBoard)
registerBoard(doudizhuBoard)
registerBoard(laneBoard)
