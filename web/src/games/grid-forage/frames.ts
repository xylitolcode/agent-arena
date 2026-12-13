import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'
import type { GridFrame } from './types'

type VisibleShape = { pos?: [number, number]; food?: [number, number][] }
type MockPlayer = { seat: number; x: number; y: number; score?: number }
type MockFood = { x: number; y: number }

// 通用回放 turn -> 网格帧
export function frameFromReplayTurn(turn: ReplayTurn): GridFrame {
  const players: GridFrame['players'] = []
  let food: [number, number][] = []
  for (const o of turn.obs ?? []) {
    const v = o.visible as VisibleShape
    if (v.pos) players.push({ seat: o.seat, pos: v.pos })
    if (v.food && food.length === 0) food = v.food
  }
  return { tick: turn.t, players, food }
}

// M5 Live 状态帧（草案）-> 网格帧
export function frameFromLiveState(frame: LiveStateFrame): GridFrame {
  const players = (frame.players as MockPlayer[]).map((p) => ({
    seat: p.seat,
    pos: [p.x, p.y] as [number, number],
    score: p.score,
  }))
  const food = (frame.food as MockFood[]).map((f) => [f.x, f.y] as [number, number])
  return { tick: frame.tick, players, food }
}
