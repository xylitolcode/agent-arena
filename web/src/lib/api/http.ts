import type {
  ApiClient,
  Challenger,
  ChallengerDetail,
  ChallengerPrompt,
  ChallengeRequest,
  ChallengeResult,
  CreateLiveSessionRequest,
  GameInfo,
  HealthStatus,
  LadderRow,
  LiveSessionInfo,
  Opponent,
  ReadyStatus,
  ReplayMeta,
} from './types'
import type { ArenaReplay } from '@/types'

// 默认走同源（dev 用 Vite proxy 或直接配 VITE_API_BASE=http://127.0.0.1:8000）
const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    throw new Error(`API ${res.status} ${res.statusText} ${text}`.trim())
  }
  return (await res.json()) as T
}

export class HttpApi implements ApiClient {
  readonly mode = 'http' as const

  health(): Promise<HealthStatus> {
    return request<HealthStatus>('/health')
  }

  ready(): Promise<ReadyStatus> {
    return request<ReadyStatus>('/ready')
  }

  async listGames(): Promise<GameInfo[]> {
    const res = await request<{ games: GameInfo[] }>('/api/games')
    return res.games
  }

  async listOpponents(game: string): Promise<Opponent[]> {
    const res = await request<{ opponents: Opponent[] }>(
      `/api/opponents?game=${encodeURIComponent(game)}`,
    )
    return res.opponents
  }

  createChallenge(req: ChallengeRequest): Promise<ChallengeResult> {
    return request<ChallengeResult>('/api/challenge', {
      method: 'POST',
      body: JSON.stringify(req),
    })
  }

  async getLadder(gameId?: string): Promise<LadderRow[]> {
    const q = gameId ? `?game_id=${encodeURIComponent(gameId)}` : ''
    const res = await request<{ entries: LadderRow[] }>(`/api/ladder${q}`)
    return res.entries
  }

  getReplayMeta(matchId: string): Promise<ReplayMeta> {
    return request<ReplayMeta>(`/api/replays/${matchId}`)
  }

  getReplayBody(matchId: string): Promise<ArenaReplay> {
    return request<ArenaReplay>(`/api/replays/${matchId}/content`)
  }

  createLiveSession(req: CreateLiveSessionRequest): Promise<LiveSessionInfo> {
    return request<LiveSessionInfo>('/api/live/sessions', {
      method: 'POST',
      body: JSON.stringify(req),
    })
  }

  getLiveSession(sessionId: string): Promise<LiveSessionInfo> {
    return request<LiveSessionInfo>(`/api/live/sessions/${sessionId}`)
  }

  async listChallengers(): Promise<Challenger[]> {
    // 兼容 {items:[]} / {challengers:[]} / 裸数组
    const res = await request<Challenger[] | { items?: Challenger[]; challengers?: Challenger[] }>(
      '/api/challengers',
    )
    if (Array.isArray(res)) return res
    return res.items ?? res.challengers ?? []
  }

  getChallenger(handle: string): Promise<ChallengerDetail> {
    return request<ChallengerDetail>(`/api/challengers/${encodeURIComponent(handle)}`)
  }

  getChallengerPrompt(slug: string): Promise<ChallengerPrompt> {
    return request<ChallengerPrompt>(`/api/agent/games/${encodeURIComponent(slug)}/challenger-prompt`)
  }
}
