import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'

// 观战/回放渲染模板类型，按游戏能力选择（见 docs 09）
export type ViewerType =
  | 'realtime-grid'
  | 'turn-based-board'
  | 'card-table'
  | 'submit-eval'
  | 'generic'

export interface GameMeta {
  slug: string
  name: string
  viewerType: ViewerType
  // 棋盘边长（网格类游戏）；未填渲染器按默认 16 处理
  gridSize?: number
}

// 每个游戏实现的渲染器契约。平台把 live 的 WS 帧或 replay 的 turn 喂进来，
// 渲染器只理解本游戏的 observation 形状。live 与 replay 共用同一渲染器。
export interface GameRenderer<TObs = unknown> {
  mount(container: HTMLElement, meta: GameMeta): void | Promise<void>
  update(frame: TObs): void
  seek(turnIndex: number): void
  destroy(): void
}

export interface GamePlugin<TObs = unknown> {
  meta: GameMeta
  createRenderer(): GameRenderer<TObs>
  // 可选：把通用 replay turn / live 状态帧转换成该游戏的渲染帧（游戏特定逻辑收敛在插件内）
  frameFromReplayTurn?(turn: ReplayTurn): TObs
  frameFromLiveState?(frame: LiveStateFrame): TObs
}
