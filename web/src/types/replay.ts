// 对齐 docs/guides/04 回放格式：自包含单 JSON 文档

export interface ReplayBot {
  seat: number
  name: string
  kind: 'user' | 'baseline'
  /** 组队局：队伍标签（与 ArenaReplay.teams 对应）；自由混战没有 */
  team?: string
}

export interface ReplayObservation {
  seat: number
  visible: Record<string, unknown>
  /** 该座位视角的私有信息（牌类：底牌）。老回放没有这个字段。 */
  private?: Record<string, unknown>
}

export interface ReplayAction {
  seat: number
  [key: string]: unknown
}

export interface ReplayTurn {
  t: number
  obs?: ReplayObservation[]
  actions?: ReplayAction[]
  events?: Array<Record<string, unknown>>
  hash: string
}

export interface ReplayResults {
  scores: number[]
  stop: { rule: string; turn: number }
  /** 组队局：队总分（键 = 队伍标签）与胜队 */
  team_scores?: Record<string, number>
  winner_team?: string | null
}

export interface ReplayFinalFrame {
  t: number
  obs?: ReplayObservation[]
}

export interface ArenaReplay {
  format: 'arena-replay'
  version: number
  /** 回放所属游戏 slug；改动前的旧回放没有这个字段 */
  game_slug?: string
  gameVersion: string
  seed: number
  config: Record<string, unknown>
  bots: ReplayBot[]
  /** 组队局：每座队伍标签（与 bots[].seat 对齐）；自由混战没有 */
  teams?: string[]
  turns: ReplayTurn[]
  // 终局帧：最后一手走完后的局面。老回放没有这个字段
  final?: ReplayFinalFrame
  results: ReplayResults
}
