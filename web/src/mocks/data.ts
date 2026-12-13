import type { LadderEntry } from '@/types'
import type { GameInfo, Opponent, ReplayMeta } from '@/lib/api/types'

export const MOCK_GAMES_DATA: GameInfo[] = [
  {
    slug: 'grid-forage',
    name: '网格抢食',
    ruleset_version: '1.0.0',
    min_players: 2,
    max_players: 2,
    status: 'active',
    difficulty_stars: 3,
    time_limit_s: 200,
    default_config: { size: 8, max_ticks: 200, food: 16 },
    actions: ['N', 'S', 'E', 'W', 'STAY'],
    kernel: 'arena_engine:GridFood',
    frontend: {
      cover: 'assets/cover.svg',
      tagline: '8×8 棋盘抢食，比谁吃得多',
      colors: { primary: '#4f8ef7', board: '#1c2333' },
      board: 'grid2d',
      viewer: 'grid2d@1',
    },
  },
  {
    slug: 'tic-tac-toe',
    name: '井字棋（示例）',
    ruleset_version: '0.1.0',
    min_players: 2,
    max_players: 2,
    status: 'active',
    difficulty_stars: 1,
    time_limit_s: 60,
    default_config: { size: 3 },
    actions: ['X', 'O'],
    frontend: { tagline: '三连成线即胜', colors: { primary: '#a78bfa' }, board: 'grid2d', viewer: 'grid2d@1' },
  },
]

export const MOCK_OPPONENTS: Record<string, Opponent[]> = {
  'grid-forage': [
    { game: 'grid-forage', kind: 'baseline', name: 'tier0_random', difficulty: 'easy', label: '随机（入门）', desc: '随机走合法动作，用于验证接入', is_default: true },
    { game: 'grid-forage', kind: 'baseline', name: 'tier1_rule', difficulty: 'medium', label: '规则（初级）', desc: '朝向食物的基础规则策略', is_default: false },
    { game: 'grid-forage', kind: 'baseline', name: 'tier2_heuristic', difficulty: 'hard', label: '启发（进阶）', desc: '带回避与贪心的启发式策略', is_default: false },
  ],
  'tic-tac-toe': [
    { game: 'tic-tac-toe', kind: 'baseline', name: 'tier0_random', difficulty: 'easy', label: '随机', desc: '示例基线', is_default: true },
  ],
}

type MockLadderEntry = LadderEntry & { game: string }

export const MOCK_LADDER: MockLadderEntry[] = [
  { game: 'grid-forage', ladderId: 'l_grid', botVersionId: 'bv_a', botName: 'alice/greedy-v3', ownerHandle: 'alice', rating: 1732, rd: 62, matchesPlayed: 88, wins: 61, losses: 22, draws: 5, lastPlayedAt: '2026-12-13T10:20:00Z' },
  { game: 'grid-forage', ladderId: 'l_grid', botVersionId: 'bv_b', botName: 'bob/swarm-v1', ownerHandle: 'bob', rating: 1688, rd: 71, matchesPlayed: 64, wins: 41, losses: 19, draws: 4, lastPlayedAt: '2026-12-13T09:10:00Z' },
  { game: 'grid-forage', ladderId: 'l_grid', botVersionId: 'bv_c', botName: 'carol/path-v2', ownerHandle: 'carol', rating: 1641, rd: 80, matchesPlayed: 52, wins: 30, losses: 18, draws: 4, lastPlayedAt: '2026-12-12T21:00:00Z' },
  { game: 'grid-forage', ladderId: 'l_grid', botVersionId: 'bv_tier2', botName: 'tier2_heuristic', rating: 1608, rd: 62, matchesPlayed: 1, wins: 1, losses: 0, draws: 0, lastPlayedAt: '2026-12-14T10:00:00Z' },
  { game: 'grid-forage', ladderId: 'l_grid', botVersionId: 'bv_tier0', botName: 'tier0_random', rating: 1592, rd: 95, matchesPlayed: 2, wins: 0, losses: 2, draws: 0, lastPlayedAt: '2026-12-14T10:00:00Z' },
  { game: 'tic-tac-toe', ladderId: 'l_ttt', botVersionId: 'bv_t1', botName: 'frank/minimax', ownerHandle: 'frank', rating: 1790, rd: 55, matchesPlayed: 120, wins: 98, losses: 12, draws: 10, lastPlayedAt: '2026-12-13T11:00:00Z' },
]

export const MOCK_REPLAY_META: Record<string, ReplayMeta> = {
  m_demo1: {
    match_id: 'm_demo1',
    seed: 8675309,
    hash_alg: 'sha256',
    hash_val: 'bbbb000000000002',
    visibility: 'public',
    object_key: 'matches/m_demo1.json',
    turns: 3,
    scores: '[14, 2]',
    created_at: '2026-12-14T10:00:00+00:00',
  },
}
