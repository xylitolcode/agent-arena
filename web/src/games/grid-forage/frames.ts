import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'
import type { GridFrame } from './types'

type VisiblePlayer = { seat: number; pos: [number, number]; score?: number }
type VisibleShape = {
  // 真实后端：visible.players 为整盘玩家列表
  players?: VisiblePlayer[]
  food?: [number, number][]
  // 兼容旧 mock：visible.pos 为当前座位坐标
  pos?: [number, number]
}

// 通用回放 turn -> 网格帧（优先读 visible.players 全量，兼容旧 visible.pos）
export function frameFromReplayTurn(turn: ReplayTurn): GridFrame {
  const players: GridFrame['players'] = []
  let food: [number, number][] = []
  for (const o of turn.obs ?? []) {
    const v = o.visible as VisibleShape
    if (v.players && v.players.length > 0 && players.length === 0) {
      for (const p of v.players) {
        players.push({ seat: p.seat, pos: [p.pos[0], p.pos[1]], score: p.score })
      }
    } else if (v.pos) {
      players.push({ seat: o.seat, pos: v.pos })
    }
    if (v.food && food.length === 0) food = v.food
  }
  return { tick: turn.t, players, food }
}

// M5 Live 状态帧（真实后端：players.pos 为坐标对，food 为 [x,y] 数组）-> 网格帧
export function frameFromLiveState(frame: LiveStateFrame): GridFrame {
  const players = frame.players.map((p) => ({
    seat: p.seat,
    pos: [p.pos[0], p.pos[1]] as [number, number],
    score: p.score,
  }))
  const food = frame.food.map((f) => [f[0], f[1]] as [number, number])
  return { tick: frame.tick, players, food }
}
