import type { ReplayVisibility, SeatOutcome } from '@/types'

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
}

// 目录枚举：游戏（GET /api/games）
export interface GameInfo {
  slug: string
  name: string
  ruleset_version: string
  min_players: number
  max_players: number
  status: string
}

// 目录枚举：可挑战对手（GET /api/opponents，本阶段 kind 恒为 baseline）
export interface Opponent {
  game: string
  kind: 'baseline'
  name: string
  difficulty: string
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

// ---- M5 Live WS 帧（草案，字段可能微调）----
export interface LiveStateFrame {
  type: 'state'
  tick: number
  you: number
  players: unknown[]
  food: unknown[]
  ts: number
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
}

export type LiveServerFrame = LiveStateFrame | LiveEventFrame | LiveEndFrame

export interface LiveJoinFrame {
  type: 'join'
  seat: number
}

export interface LiveLeaveFrame {
  type: 'leave'
}

export type LiveClientFrame = LiveJoinFrame | LiveLeaveFrame

/**
 * 前端统一数据访问面。MockApi / HttpApi 实现同一接口，
 * 通过 VITE_API_MODE 切换，调用方代码不变。
 */
export interface ApiClient {
  readonly mode: 'mock' | 'http'
  health(): Promise<HealthStatus>
  ready(): Promise<ReadyStatus>
  listGames(): Promise<GameInfo[]>
  listOpponents(game: string): Promise<Opponent[]>
  createChallenge(req: ChallengeRequest): Promise<ChallengeResult>
  getLadder(gameId?: string): Promise<LadderRow[]>
  getReplayMeta(matchId: string): Promise<ReplayMeta>
}
