// 对齐 docs/guides/03 数据模型（前端视角，字段用 camelCase）

export type ID = string

export type GameVisibilityMode = 'fog_of_war' | 'full' | 'hidden_info'
export type GameStatus = 'active' | 'deprecated'
export type BotVisibility = 'private' | 'public'
export type BotStatus = 'active' | 'banned'
export type BuildStatus = 'pending' | 'building' | 'success' | 'failed'
export type MatchMode = 'ladder' | 'challenge' | 'live' | 'tournament'
export type MatchStatus = 'queued' | 'running' | 'finished' | 'error' | 'voided'
export type SeatOutcome = 'win' | 'loss' | 'draw' | 'timeout' | 'crash' | 'disqualified'
export type LiveSessionStatus = 'idle' | 'running' | 'finished'
export type ReplayVisibility = 'public' | 'participants_only'

export interface User {
  id: ID
  handle: string
  role: string
  ratingGlobal: number
  createdAt: string
}

export interface Game {
  id: ID
  slug: string
  name: string
  rulesetVersion: string
  engineImage: string
  visibilityMode: GameVisibilityMode
  maxPlayers: number
  minPlayers: number
  tickRateMs: number
  baselineBotVersionId?: ID | null
  status: GameStatus
}

export interface GameVersion {
  id: ID
  gameId: ID
  version: string
  engineImageDigest: string
  deprecatedAt?: string | null
}

export interface Bot {
  id: ID
  ownerId: ID
  gameId: ID
  name: string
  visibility: BotVisibility
  status: BotStatus
  createdAt: string
}

// 提交后不可变
export interface BotVersion {
  id: ID
  botId: ID
  version: string
  sourceBundleKey: string
  buildImageDigest?: string
  language: string
  entrypoint: string
  buildStatus: BuildStatus
  buildLogKey?: string
  createdAt: string
}

export interface BaselineBot {
  id: ID
  gameId: ID
  name: string
  difficulty: string
  botVersionId: ID
  isDefault: boolean
}

export interface Match {
  id: ID
  gameId: ID
  gameVersionId: ID
  mode: MatchMode
  status: MatchStatus
  seed: number
  createdBy?: ID
  createdAt: string
  startedAt?: string | null
  finishedAt?: string | null
  replayKey?: string | null
  resultJson?: Record<string, unknown> | null
}

export interface MatchSeat {
  id: ID
  matchId: ID
  seatIndex: number
  botVersionId: ID
  userId?: ID | null
  isBaseline: boolean
  ratingBefore?: number | null
  ratingAfter?: number | null
  score?: number | null
  outcome?: SeatOutcome | null
  logKey?: string | null
}

export interface Ladder {
  id: ID
  gameId: ID
  name: string
  seasonId: string
  eloK: number
  rankingAlgo: string
}

export interface LadderEntry {
  ladderId: ID
  botVersionId: ID
  rating: number
  rd: number
  matchesPlayed: number
  wins: number
  losses: number
  draws: number
  lastPlayedAt?: string | null
  // 展示用富字段（后端返回或前端 join）
  rank?: number
  botName?: string
  ownerHandle?: string
}

export interface LiveSession {
  id: ID
  gameId: ID
  status: LiveSessionStatus
  maxPlayers: number
  tickRateMs: number
  visibility: GameVisibilityMode
  createdBy?: ID
}

export interface LiveSeat {
  sessionId: ID
  seatIndex: number
  botVersionId: ID
  userId?: ID | null
  status: string
}

export interface ReplayIndex {
  id: ID
  matchId: ID
  viewerFormat: string
  hashAlg: string
  hashVal: string
  visibility: ReplayVisibility
  objectKey: string
}
