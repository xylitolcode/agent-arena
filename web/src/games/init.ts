import { gomokuBoard } from './boards/gomoku'
import { grid2dBoard } from './boards/grid2d'
import { pokerBoard } from './boards/poker'
import { doudizhuBoard } from './boards/doudizhu'
import { laneBoard } from './boards/lane'
import { registerBoard } from './boards/registry'

// 注册所有内置棋盘渲染类型。新增的是「board 类型」而非「单个游戏」——
// 同为 grid2d 的新游戏无需改这里；新 board 类型才在此追加一行。
registerBoard(grid2dBoard)
registerBoard(gomokuBoard)
registerBoard(pokerBoard)
registerBoard(doudizhuBoard)
registerBoard(laneBoard)
