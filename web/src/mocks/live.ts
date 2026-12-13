import type { LiveStateFrame } from '@/lib/api/types'

export interface MockLiveHandle {
  stop(): void
}

/**
 * Mock 实时对局：按 tick 产出 M5 草案的 state 帧。
 * 真接口就绪后换成 ws://.../ws/live/{session} 订阅即可（帧结构一致）。
 */
export function createMockLive(
  onFrame: (f: LiveStateFrame) => void,
  opts?: { intervalMs?: number; maxTicks?: number; grid?: number },
): MockLiveHandle {
  const grid = opts?.grid ?? 8
  const interval = opts?.intervalMs ?? 300
  const maxTicks = opts?.maxTicks ?? 80
  let tick = 0
  let stopped = false

  const rand = () => Math.floor(Math.random() * grid)
  const food: { x: number; y: number }[] = Array.from({ length: 6 }, () => ({ x: rand(), y: rand() }))
  const players = [
    { seat: 0, x: 1, y: 2, score: 0 },
    { seat: 1, x: 6, y: 5, score: 0 },
  ]
  const dirs = [
    [1, 0],
    [-1, 0],
    [0, 1],
    [0, -1],
  ]

  function emit() {
    onFrame({
      type: 'state',
      tick,
      you: 0,
      players: players.map((p) => ({ seat: p.seat, pos: [p.x, p.y] as [number, number], score: p.score })),
      food: food.map((f) => [f.x, f.y] as [number, number]),
      ts: Date.now(),
    })
  }

  function stop() {
    if (stopped) return
    stopped = true
    clearInterval(timer)
  }

  function step() {
    for (const p of players) {
      const d = dirs[Math.floor(Math.random() * dirs.length)]
      p.x = Math.min(grid - 1, Math.max(0, p.x + d[0]))
      p.y = Math.min(grid - 1, Math.max(0, p.y + d[1]))
      const fi = food.findIndex((f) => f.x === p.x && f.y === p.y)
      if (fi >= 0) {
        food.splice(fi, 1)
        p.score += 1
        food.push({ x: rand(), y: rand() })
      }
    }
    tick += 1
    emit()
    if (tick >= maxTicks) stop()
  }

  const timer = setInterval(step, interval)
  emit()
  return { stop }
}
