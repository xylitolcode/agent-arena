import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'

/**
 * 统一可视帧：棋盘类(board=grid2d 等)渲染的唯一输入。
 * live WS 的 state 与 replay 的 turn 都归一到它（契约与后端 MS-017 对齐）。
 */
export interface ViewFrame {
  size: number
  players: { seat: number; pos: [number, number]; score?: number }[]
  food: [number, number][]
  /** 落子类棋盘（board=gomoku 等）：size 行字符串，B/W/. */
  board?: string[]
  /** 最后一手坐标与胜利连线，供落子类渲染器高亮。 */
  lastMove?: [number, number] | null
  winLine?: [number, number][]
  turn?: number
}

export interface BoardStyle {
  primary?: string
  board?: string
}

export interface BoardRenderOptions {
  size: number
  style: BoardStyle
}

/** 渲染器契约：平台把 ViewFrame 喂进来，渲染器只理解本 board 类型。 */
export interface BoardRenderer {
  mount(container: HTMLElement, opts: BoardRenderOptions): void | Promise<void>
  update(frame: ViewFrame): void
  seek?(turnIndex: number): void
  destroy(): void
}

/**
 * 一种棋盘渲染类型（如 grid2d）。注册在 board registry，
 * 由 /api/games 的 frontend.board 选择；新增同类游戏零前端代码。
 */
export interface BoardType {
  board: string
  createRenderer(): BoardRenderer
  frameFromLiveState(frame: LiveStateFrame, size: number): ViewFrame
  frameFromReplayTurn(turn: ReplayTurn, size: number): ViewFrame
}

/** 从 GET /api/games 派生、供 GameView/页面使用的游戏视图描述。 */
export interface GameViewDescriptor {
  slug: string
  name: string
  board: string
  viewer?: string
  size: number
  style: BoardStyle
}
