import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'

/** 牌桌类（board=poker）一个座位的公共信息。 */
export interface PokerSeatView {
  seat: number
  stack: number
  /** 本街已下注 */
  bet: number
  folded: boolean
  allin: boolean
  /** 已知底牌：摊牌后、回放、或本人视角 */
  cards: string[]
}

export interface PokerFrame {
  /** 公共牌 0..5 张，形如 "As" */
  board: string[]
  pot: number
  /** 0 翻前 1 翻牌 2 转牌 3 河牌 4 摊牌 */
  street: number
  streetName: string
  handNo: number
  /** 庄家位，-1 表示无 */
  button: number
  /** 该谁说话 */
  toAct: number | null
  seats: PokerSeatView[]
  lastResult?: { label?: string; winners?: number[]; deltas?: number[] } | null
}

/** 斗地主类（board=doudizhu）一个座位的公开信息。 */
export interface DdzSeatView {
  seat: number
  /** landlord | farmer | ""（还没定地主） */
  role: string
  cardsLeft: number
  played: number
  /** 累计积分 */
  score: number
}

export interface DdzFrame {
  /** bid 叫分 / play 出牌 / over 本局结算 */
  phase: string
  handNo: number
  landlord: number
  base: number
  mult: number
  bid: number
  toAct: number | null
  /** 底牌 3 张（定地主后公开） */
  bottom: string[]
  seats: DdzSeatView[]
  lastPlay?: { seat: number; cards: string[]; type: string } | null
  lastResult?: { winners?: number[]; label?: string; deltas?: number[]; mult?: number } | null
  /** 已知手牌：实时只有自己，回放里是三家 */
  hands: Record<number, string[]>
  /** 当前视角座位 */
  you: number
}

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
  /** 牌桌类（board=poker）的整桌快照。 */
  poker?: PokerFrame
  /** 斗地主类（board=doudizhu）的整桌快照。 */
  ddz?: DdzFrame
}

export interface BoardStyle {
  primary?: string
  board?: string
}

export interface BoardRenderOptions {
  size: number
  style: BoardStyle
  /** 座位显示名（seat -> 名字）；牌桌类渲染器用，缺省则显示「座位 N」。 */
  seatNames?: Record<number, string>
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
  /** manifest 的座位数：min==max 的固定座位游戏（三人斗地主等）按它开桌 */
  minPlayers?: number
  maxPlayers?: number
}
