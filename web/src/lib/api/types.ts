import type { ArenaReplay, ReplayVisibility, SeatOutcome } from '@/types'

// 与 docs/api/backend-api.md 对齐（M3/M4 已实现；M5 Live WS 草案）

export interface HealthStatus {
  status: string
}

export interface ReadyStatus {
  status: string
  checks: Record<string, string>
}

// ---- M3 挑战 ----
export interface ChallengeRequest {
  baseline: string
  opponent?: string
  affect_ladder?: boolean
  game_slug?: string
}

// 目录枚举：游戏（GET /api/games，MS-017 插件清单驱动）
export interface GameFrontendInfo {
  cover?: string
  tagline?: string
  colors?: Record<string, string>
  board?: string // 渲染类型：grid2d / linear / ...
  viewer?: string // 渲染契约版本，如 grid2d@1
}

export interface GameInfo {
  slug: string
  name: string
  ruleset_version: string
  min_players: number
  max_players: number
  status: string
  difficulty_stars?: number
  time_limit_s?: number
  default_config?: Record<string, unknown>
  actions?: string[]
  kernel?: string
  frontend?: GameFrontendInfo
}

// 目录枚举：可挑战对手（GET /api/opponents，本阶段 kind 恒为 baseline）
export interface Opponent {
  game: string
  kind: 'baseline'
  name: string
  difficulty: string // easy | medium | hard
  label: string
  desc: string
  is_default: boolean
}

export interface RatingEntry {
  name: string
  rating: number
  wins: number
  losses: number
  draws: number
  played: number
}

export interface ChallengeRating {
  bot_a: RatingEntry
  bot_b: RatingEntry
}

export interface ChallengeResult {
  match_id: string
  seed: number
  affect_ladder: boolean
  scores: [number, number]
  outcomes: [SeatOutcome, SeatOutcome]
  replay_key: string
  turns: number
  rating: ChallengeRating | null
}

// ---- M4 榜单 ----
export interface LadderRow {
  rank: number
  bot_name: string
  rating: number
  wins: number
  losses: number
  draws: number
  played: number
}

// ---- M4 回放元数据 ----
export interface ReplayMeta {
  match_id: string
  seed: number
  hash_alg: string
  hash_val: string
  visibility: ReplayVisibility
  object_key: string
  turns: number
  scores: string
  created_at: string
}

// ---- M5 Live 会话 REST（对齐 docs/api/backend-api.md 第 6 节）----
export interface CreateLiveSessionRequest {
  game_slug: string
  seat_a?: string
  seat_b?: string
  seed?: number | null
  tick_rate_ms?: number
  visibility?: 'public' | 'participants_only'
}

export interface LiveSeatInfo {
  seat_index: number
  bot_name: string
  kind: string
  status: string
}

export interface LiveSessionInfo {
  session_id: string
  game_slug: string
  status: string
  seed: number
  max_players: number
  tick_rate_ms: number
  visibility: string
  created_at: string
  finished_at: string | null
  seats: LiveSeatInfo[]
}

// ---- 挑战者(Agent) 概览：公开只读（对齐老金 MS-016 / T13-1 实际字段）----
export interface Challenger {
  handle: string
  owner_id: string
  created_at: string
  bot_total: number
  bot_active: number
  primary_bot_name: string | null
  primary_bot_id: string | null
  rating: number | null
  wins: number | null
  losses: number | null
  draws: number | null
  played: number | null
  dev_seconds: number | null
  speed_bonus: number
  combined: number
}

export interface ChallengerBot {
  bot_id: string
  name: string
  game_slug: string
  language: string
  version: number
  build_status: string // queued | building | built | failed
  lifecycle_status: string // active | retired
  is_primary: boolean
  parent_id: string
  created_at: string
  rating: number | null
  wins: number | null
  losses: number | null
  draws: number | null
  played: number | null
}

export interface ChallengerDetail extends Challenger {
  bots: ChallengerBot[]
}

// ---- 挑战提示词（复制给挑战者 Agent 的成品 markdown）----
export interface ChallengerPrompt {
  slug: string
  format: string
  prompt: string
}

// ---- M5 Live WS 帧（对齐真实后端：players 用 pos:[x,y]，food 为 [x,y] 数组）----
export interface LivePlayerState {
  seat: number
  pos: [number, number]
  score: number
}

export interface LiveStateFrame {
  type: 'state'
  tick: number
  you: number
  players: LivePlayerState[]
  food: [number, number][]
  ts: number
  /** 落子类棋盘（gomoku 等）：board 为 size 行 B/W/. 字符串 */
  size?: number
  board?: string[]
  turn?: number
  last_move?: [number, number] | null
  win_line?: [number, number][]
  winner?: number | null
}

export interface LiveEventFrame {
  type: 'event'
  tick: number
  events: string[]
}

export interface LiveEndFrame {
  type: 'end'
  scores: [number, number]
  outcomes: [SeatOutcome, SeatOutcome]
  stop: string
  /** 终局快照：与 state 帧同形，用于渲染最后一手/胜负线 */
  tick?: number
  size?: number
  board?: string[]
  turn?: number
  last_move?: [number, number] | null
  win_line?: [number, number][]
  winner?: number | null
  players?: LivePlayerState[]
  food?: [number, number][]
}

export interface LiveJoinedFrame {
  type: 'joined'
  session_id: string
  seat: number
}

export type LiveServerFrame = LiveJoinedFrame | LiveStateFrame | LiveEventFrame | LiveEndFrame

export interface LiveJoinFrame {
  type: 'join'
  seat: number
}

export interface LiveLeaveFrame {
  type: 'leave'
}

export type LiveClientFrame = LiveJoinFrame | LiveLeaveFrame

/** 前端统一数据访问面：HttpApi 实现，调用方只依赖此接口。 */
export interface ApiClient {
  health(): Promise<HealthStatus>
  ready(): Promise<ReadyStatus>
  listGames(): Promise<GameInfo[]>
  listOpponents(game: string): Promise<Opponent[]>
  createChallenge(req: ChallengeRequest): Promise<ChallengeResult>
  getLadder(gameId?: string): Promise<LadderRow[]>
  getReplayMeta(matchId: string): Promise<ReplayMeta>
  getReplayBody(matchId: string): Promise<ArenaReplay>
  createLiveSession(req: CreateLiveSessionRequest): Promise<LiveSessionInfo>
  getLiveSession(sessionId: string): Promise<LiveSessionInfo>
  listChallengers(): Promise<Challenger[]>
  getChallenger(handle: string): Promise<ChallengerDetail>
  getChallengerPrompt(slug: string): Promise<ChallengerPrompt>
}

/** 游戏主图地址（后端静态下发；缺失 404，页面需兜底占位）。 */
export function gameCoverUrl(slug: string): string {
  const base = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''
  return `${base}/api/games/${encodeURIComponent(slug)}/cover`
}
