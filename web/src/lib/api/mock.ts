import type { ArenaReplay, SeatOutcome } from '@/types'
import type {
  ApiClient,
  Challenger,
  ChallengerDetail,
  ChallengerPrompt,
  ChallengeRating,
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
import { MOCK_GAMES_DATA, MOCK_LADDER, MOCK_OPPONENTS, MOCK_REPLAY_META } from '@/mocks/data'
import { MOCK_REPLAY } from '@/mocks/replay'
import { MOCK_CHALLENGERS, MOCK_CHALLENGER_BOTS } from '@/mocks/challengers'

export class MockApi implements ApiClient {
  readonly mode = 'mock' as const

  async health(): Promise<HealthStatus> {
    return { status: 'ok' }
  }

  async ready(): Promise<ReadyStatus> {
    return { status: 'ok', checks: { postgres: 'ok', redis: 'ok' } }
  }

  async listGames(): Promise<GameInfo[]> {
    return MOCK_GAMES_DATA
  }

  async listOpponents(game: string): Promise<Opponent[]> {
    return MOCK_OPPONENTS[game] ?? []
  }

  async getLadder(gameId?: string): Promise<LadderRow[]> {
    const g = gameId ?? 'grid-forage'
    return MOCK_LADDER.filter((e) => e.game === g)
      .slice()
      .sort((a, b) => b.rating - a.rating)
      .map((e, i) => ({
        rank: i + 1,
        bot_name: e.botName ?? e.botVersionId,
        rating: e.rating,
        wins: e.wins,
        losses: e.losses,
        draws: e.draws,
        played: e.matchesPlayed,
      }))
  }

  async createChallenge(req: ChallengeRequest): Promise<ChallengeResult> {
    const wins = Math.random() > 0.5
    const scores: [number, number] = wins ? [14, 2] : [2, 14]
    const outcomes: [SeatOutcome, SeatOutcome] = wins ? ['win', 'loss'] : ['loss', 'win']
    const rating: ChallengeRating | null = req.affect_ladder
      ? {
          bot_a: { name: req.baseline, rating: 1608, wins: wins ? 1 : 0, losses: wins ? 0 : 1, draws: 0, played: 1 },
          bot_b: { name: req.opponent ?? 'tier0_random', rating: 1592, wins: wins ? 0 : 1, losses: wins ? 1 : 0, draws: 0, played: 1 },
        }
      : null
    return {
      match_id: `m_${Date.now()}`,
      seed: Math.floor(Math.random() * 1_000_000),
      affect_ladder: Boolean(req.affect_ladder),
      scores,
      outcomes,
      replay_key: `matches/m_${Date.now()}.json`,
      turns: 31,
      rating,
    }
  }

  async getReplayMeta(matchId: string): Promise<ReplayMeta> {
    const r = MOCK_REPLAY_META[matchId]
    if (!r) throw new Error('replay not found')
    return r
  }

  async getReplayBody(_matchId: string): Promise<ArenaReplay> {
    return MOCK_REPLAY
  }

  async createLiveSession(req: CreateLiveSessionRequest): Promise<LiveSessionInfo> {
    return {
      session_id: `mock_${Date.now()}`,
      game_slug: req.game_slug,
      status: 'pending',
      seed: 8675309,
      max_players: 2,
      tick_rate_ms: req.tick_rate_ms ?? 300,
      visibility: req.visibility ?? 'public',
      created_at: new Date().toISOString(),
      finished_at: null,
      seats: [
        { seat_index: 0, bot_name: req.seat_a ?? 'tier1_rule', kind: 'baseline', status: 'ready' },
        { seat_index: 1, bot_name: req.seat_b ?? 'tier0_random', kind: 'baseline', status: 'ready' },
      ],
    }
  }

  async getLiveSession(sessionId: string): Promise<LiveSessionInfo> {
    return {
      session_id: sessionId,
      game_slug: 'grid-forage',
      status: 'running',
      seed: 8675309,
      max_players: 2,
      tick_rate_ms: 300,
      visibility: 'public',
      created_at: new Date().toISOString(),
      finished_at: null,
      seats: [
        { seat_index: 0, bot_name: 'tier1_rule', kind: 'baseline', status: 'ready' },
        { seat_index: 1, bot_name: 'tier0_random', kind: 'baseline', status: 'ready' },
      ],
    }
  }

  async listChallengers(): Promise<Challenger[]> {
    return MOCK_CHALLENGERS
  }

  async getChallenger(handle: string): Promise<ChallengerDetail> {
    const c = MOCK_CHALLENGERS.find((x) => x.handle === handle)
    if (!c) throw new Error('challenger not found')
    return { ...c, bots: MOCK_CHALLENGER_BOTS[handle] ?? [] }
  }

  async getChallengerPrompt(slug: string): Promise<ChallengerPrompt> {
    return {
      slug,
      format: 'markdown',
      prompt: `# 挑战 ${slug}\n\n1. POST /api/agent/register 注册拿 token\n2. POST /api/agent/bots 提交 bot\n3. POST /api/agent/matches 对基线开战\n4. GET /api/agent/ladder 看排名`,
    }
  }
}
