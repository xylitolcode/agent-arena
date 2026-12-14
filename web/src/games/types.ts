import type { LiveStateFrame, SandboxRef } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'

/**
 * 统一可视帧：棋盘类(board=grid2d 等)渲染的唯一输入。
 * live WS 的 state 与 replay 的 turn 都归一到它（契约与后端 MS-017 对齐）。
 *
 * 平台只认这里的公共字段；游戏私有数据一律走 extra，由对应 board/沙盘自行解释，
 * 平台当不透明数据，不 import、不 if(slug)、不读具体键。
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
  /**
   * 游戏私有数据（牌桌/斗地主/推塔等）。结构由 games/boards 层自己定义，
   * 平台只透传、不解读；键名与结构随游戏/沙盘，不进平台类型。
   */
  extra?: Record<string, unknown>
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
  /** 游戏展示名（manifest.name），渲染器画抬头用，别写死游戏名。 */
  name?: string
  /** 队伍显示名（manifest.backend.teams.labels），渲染器画队名用。 */
  teamLabels?: string[]
}

/** 渲染器契约：平台把 ViewFrame 喂进来，渲染器只理解本 board 类型。 */
export interface BoardRenderer {
  mount(container: HTMLElement, opts: BoardRenderOptions): void | Promise<void>
  update(frame: ViewFrame): void
  seek?(turnIndex: number): void
  destroy(): void
}

/** 渲染层文案钩子：游戏专属的分数单位与事件翻译，别写进平台页。 */
export interface BoardLabels {
  /** 分数单位，如扑克的「筹码」；缺省「得分」。 */
  score?: string
  /** 后端事件串 → 中文；返回 null 表示本 board 不认这条（平台按原样显示）。 */
  event?(raw: string): string | null
}

/**
 * 一种棋盘渲染类型（如 grid2d）。注册在 board registry，
 * 由 /api/games 的 frontend.board 选择；新增同类游戏零前端代码。
 */
export interface BoardType {
  board: string
  createRenderer(): BoardRenderer
  /** @deprecated P4：归一逻辑已搬进沙盘 adapt，board 只留渲染兜底；frameFrom* 可缺省。 */
  frameFromLiveState?(frame: LiveStateFrame, size: number): ViewFrame
  frameFromReplayTurn?(turn: ReplayTurn, size: number): ViewFrame
  /**
   * 本 board 动作码 → 中文显示名（缺省原样显示动作码）。
   * 游戏专属招式文案属于「沙盘/渲染层」，不要写进平台页（LivePage），否则新增游戏要改平台。
   */
  actionLabel?(action: string): string
  /** 分数单位 / 事件翻译等展示文案钩子（属于渲染层，不进平台页）。 */
  labels?: BoardLabels
}

/** 从 GET /api/games 派生、供 GameView/页面使用的游戏视图描述。 */
export interface GameViewDescriptor {
  slug: string
  name: string
  board: string
  viewer?: string
  /** manifest 的 ruleset_version，adapt ctx 里给沙盘用 */
  version?: string
  size: number
  style: BoardStyle
  /** manifest 的座位数：min==max 的固定座位游戏（三人斗地主等）按它开桌 */
  minPlayers?: number
  maxPlayers?: number
  /** 组队声明（2 队 × N 人）：观战/开桌时按它给每座分队伍 */
  teams?: { count: number; size: number }
  /** 队伍显示名（与 teams.count 对齐，来自 manifest backend.teams.labels） */
  teamLabels?: string[]
  /** 沙盘声明；缺省/null = 无沙盘，前端回落 board 渲染。 */
  sandbox?: SandboxRef | null
}
