import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'
import type { BoardRenderer, BoardRenderOptions, BoardType, ViewFrame } from '../types'

const TARGET_PX = 352
const DEFAULT_SIZE = 16
// 【fallback 渲染器】仅在游戏未声明 sandbox 或沙盘加载失败时由平台回落使用；
// 新增游戏应自带 games/<slug>/sandbox/，不要再往这里加游戏专属逻辑。

// 动作码 → 中文（网格类方向键；游戏招式文案属于渲染层）
const GRID_ACTION_LABEL: Record<string, string> = {
  N: '上',
  S: '下',
  E: '右',
  W: '左',
  UP: '上',
  DOWN: '下',
  LEFT: '左',
  RIGHT: '右',
  STAY: '过',
}

function hexToInt(hex: string | undefined, fallback: number): number {
  if (!hex) return fallback
  const m = /^#?([0-9a-fA-F]{6})$/.exec(hex.trim())
  return m ? parseInt(m[1], 16) : fallback
}

// 通用网格渲染器（board=grid2d）：只认 ViewFrame，尺寸/配色由 manifest 下发。
class Grid2DRenderer implements BoardRenderer {
  private app?: import('pixi.js').Application
  private g?: import('pixi.js').Graphics
  private ready = false
  private destroyed = false
  private lastFrame?: ViewFrame
  private size = DEFAULT_SIZE
  private cell = Math.round(TARGET_PX / DEFAULT_SIZE)
  private bg = 0x0b1220
  private line = 0x1e293b
  private food = 0x34d399
  private palette = [0x60a5fa, 0xf472b6, 0xfbbf24, 0xa78bfa]

  async mount(container: HTMLElement, opts: BoardRenderOptions): Promise<void> {
    this.size = opts.size > 0 ? opts.size : DEFAULT_SIZE
    this.cell = Math.max(18, Math.round(TARGET_PX / this.size))
    this.bg = hexToInt(opts.style.board, 0x0b1220)
    // 用 manifest 主色点亮 0 号玩家，其余沿用默认色板
    this.palette = [hexToInt(opts.style.primary, 0x60a5fa), 0xf472b6, 0xfbbf24, 0xa78bfa]
    const px = this.size * this.cell
    const PIXI = await import('pixi.js')
    if (this.destroyed) return
    const app = new PIXI.Application()
    await app.init({
      width: px,
      height: px,
      backgroundAlpha: 0,
      antialias: true,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true,
    })
    if (this.destroyed) {
      app.destroy(true)
      return
    }
    container.appendChild(app.canvas)
    const g = new PIXI.Graphics()
    app.stage.addChild(g)
    this.app = app
    this.g = g
    this.ready = true
    if (this.lastFrame) this.draw(this.lastFrame)
  }

  update(frame: ViewFrame): void {
    this.lastFrame = frame
    if (this.ready) this.draw(frame)
  }

  destroy(): void {
    this.destroyed = true
    this.ready = false
    if (this.app) {
      this.app.destroy(true)
      this.app = undefined
      this.g = undefined
    }
  }

  private draw(frame: ViewFrame): void {
    const g = this.g
    if (!g) return
    const n = this.size
    const cell = this.cell
    g.clear()
    g.rect(0, 0, n * cell, n * cell).fill(this.bg)
    for (let c = 0; c <= n; c++) g.moveTo(c * cell, 0).lineTo(c * cell, n * cell)
    for (let r = 0; r <= n; r++) g.moveTo(0, r * cell).lineTo(n * cell, r * cell)
    g.stroke({ width: 1, color: this.line, alpha: 0.9 })
    for (const [fx, fy] of frame.food) {
      g.circle(fx * cell + cell / 2, fy * cell + cell / 2, cell * 0.26).fill(this.food)
    }
    for (const p of frame.players) {
      const color = this.palette[p.seat % this.palette.length]
      g.circle(p.pos[0] * cell + cell / 2, p.pos[1] * cell + cell / 2, cell * 0.34).fill(color)
    }
  }
}

type VisiblePlayer = { seat: number; pos: [number, number]; score?: number }
type VisibleShape = {
  players?: VisiblePlayer[]
  food?: [number, number][]
  pos?: [number, number] // 兼容单座视角帧（早期格式）
}

function frameFromReplayTurn(turn: ReplayTurn, size: number): ViewFrame {
  const players: ViewFrame['players'] = []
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
  return { size, players, food }
}

// fallback: 新游戏请写沙盘 adapt（arena.sandbox@1 顶层导出 live/replay）；board.frameFrom* 仅作降级，不再新增游戏分支。
function frameFromLiveState(frame: LiveStateFrame, size: number): ViewFrame {
  return {
    size,
    players: frame.players.map((p) => ({ seat: p.seat, pos: [p.pos[0], p.pos[1]], score: p.score })),
    food: frame.food.map((f) => [f[0], f[1]] as [number, number]),
  }
}

export const grid2dBoard: BoardType = {
  board: 'grid2d',
  createRenderer: () => new Grid2DRenderer(),
  frameFromLiveState,
  frameFromReplayTurn,
  actionLabel: (a) => GRID_ACTION_LABEL[a] ?? a,
  labels: { score: '得分' },
}
