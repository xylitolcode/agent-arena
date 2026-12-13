import type { ArenaReplay, ReplayTurn } from '@/types'

function buildReplay(): ArenaReplay {
  const turns: ReplayTurn[] = []
  let pos0: [number, number] = [3, 4]
  let pos1: [number, number] = [12, 11]
  let food: [number, number][] = [
    [5, 5],
    [8, 8],
    [10, 3],
    [2, 12],
  ]
  for (let t = 0; t < 12; t++) {
    pos0 = [Math.min(15, pos0[0] + 1), pos0[1]]
    pos1 = [pos1[0], Math.max(0, pos1[1] - 1)]
    food = food.filter(([fx, fy]) => !(fx === pos0[0] && fy === pos0[1]) && !(fx === pos1[0] && fy === pos1[1]))
    const foodSnapshot = food.map((f) => [f[0], f[1]] as [number, number])
    turns.push({
      t,
      obs: [
        { seat: 0, visible: { pos: [pos0[0], pos0[1]], food: foodSnapshot } },
        { seat: 1, visible: { pos: [pos1[0], pos1[1]], food: foodSnapshot } },
      ],
      actions: [
        { seat: 0, move: 'E' },
        { seat: 1, move: 'N' },
      ],
      events: [],
      hash: `h${t}`,
    })
  }
  return {
    format: 'arena-replay',
    version: 1,
    gameVersion: '1.0.0',
    seed: 8675309,
    config: { map: 'grid-16x16', tickRate: 300 },
    bots: [
      { seat: 0, name: 'alice/greedy-v3', kind: 'user' },
      { seat: 1, name: 'baseline-tier1', kind: 'baseline' },
    ],
    turns,
    results: { scores: [1, 0], stop: { rule: 'full_time', turn: 11 } },
  }
}

export const MOCK_REPLAY: ArenaReplay = buildReplay()
