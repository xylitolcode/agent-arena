import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'
import type { BoardRenderer, BoardRenderOptions, BoardType, ViewFrame } from '../types'

const TARGET_PX = 352
const DEFAULT_SIZE = 15
// 【fallback 渲染器】仅在游戏未声明 sandbox 或沙盘加载失败时由平台回落使用；
// 新增游戏应自带 games/<slug>/sandbox/，不要再往这里加游戏专属逻辑。

function hexToInt(hex: string | undefined, fallback: number): number {
  if (!hex) return fallback
  const m = /^#?([0-9a-fA-F]{6})$/.exec(hex.trim())
  return m ? parseInt(m[1], 16) : fallback
}

function emptyBoard(size: number): string[] {
  return Array.from({ length: size }, () => '.'.repeat(size))
}

// 落子类棋盘渲染器（board=gomoku）：棋盘、星位、黑白子、最后一手、胜利连线。
// 只认 ViewFrame.board（B/W/.），尺寸与配色来自 manifest。
class GomokuRenderer implements BoardRenderer {
  private app?: import('pixi.js').Application
  private g?: import('pixi.js').Graphics
  private ready = false
  private destroyed = false
  private lastFrame?: ViewFrame
  private size = DEFAULT_SIZE
  private cell = Math.round(TARGET_PX / DEFAULT_SIZE)
  private wood = 0xd9b382
  private line = 0x7a5a34
  private primary = 0xe8b04b

  async mount(container: HTMLElement, opts: BoardRenderOptions): Promise<void> {
    this.size = opts.size > 0 ? opts.size : DEFAULT_SIZE
    this.cell = Math.max(18, Math.round(TARGET_PX / this.size))
    this.wood = hexToInt(opts.style.board, 0xd9b382)
    this.primary = hexToInt(opts.style.primary, 0xe8b04b)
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
    const px = n * cell
    const board = frame.board ?? emptyBoard(n)

    g.clear()
    g.roundRect(0, 0, px, px, 10).fill(this.wood)

    // 网格线：每格中心落子，线从半格到 n-半格
    const lo = cell / 2
    const hi = px - cell / 2
    for (let i = 0; i < n; i++) {
      const p = lo + i * cell
      g.moveTo(lo, p).lineTo(hi, p)
      g.moveTo(p, lo).lineTo(p, hi)
    }
    g.stroke({ width: 1, color: this.line, alpha: 0.85 })

    // 星位：15 路为 3/7/11（0 基），其余尺寸按中点取三点
    const stars = n === 15 ? [3, 7, 11] : n >= 9 ? [2, Math.floor(n / 2), n - 3] : [Math.floor(n / 2)]
    for (const sy of stars) {
      for (const sx of stars) {
        g.circle(lo + sx * cell, lo + sy * cell, Math.max(2, cell * 0.07)).fill(this.line)
      }
    }

    // 胜利连线先画在棋子下方，避免盖住棋子
    if (frame.winLine && frame.winLine.length >= 2) {
      const first = frame.winLine[0]
      const last = frame.winLine[frame.winLine.length - 1]
      g.moveTo(lo + first[0] * cell, lo + first[1] * cell)
        .lineTo(lo + last[0] * cell, lo + last[1] * cell)
        .stroke({ width: Math.max(3, cell * 0.16), color: this.primary, alpha: 0.55 })
    }

    for (let y = 0; y < n; y++) {
      const row = board[y] ?? ''
      for (let x = 0; x < n; x++) {
        const ch = row[x]
        if (ch !== 'B' && ch !== 'W') continue
        const cx = lo + x * cell
        const cy = lo + y * cell
        const r = cell * 0.42
        g.circle(cx, cy, r).fill({ color: ch === 'B' ? 0x161616 : 0xf2efe6 })
        g.circle(cx, cy, r).stroke({ width: 1, color: ch === 'B' ? 0x000000 : 0xb9b3a5, alpha: 0.9 })
      }
    }

    if (frame.lastMove) {
      const [lx, ly] = frame.lastMove
      g.circle(lo + lx * cell, lo + ly * cell, Math.max(2, cell * 0.12)).fill(this.primary)
    }
  }
}

type GomokuVisible = {
  size?: number
  board?: string[]
  last_move?: [number, number] | null
  win_line?: [number, number][]
  turn?: number
}

function frameFromVisible(v: GomokuVisible | undefined, fallbackSize: number): ViewFrame {
  const size = Number(v?.size) > 0 ? Number(v?.size) : fallbackSize
  return {
    size,
    players: [],
    food: [],
    board: v?.board?.length ? v.board : emptyBoard(size),
    lastMove: v?.last_move ?? null,
    winLine: v?.win_line ?? [],
    turn: v?.turn,
  }
}

function frameFromReplayTurn(turn: ReplayTurn, size: number): ViewFrame {
  for (const o of turn.obs ?? []) {
    const v = o.visible as GomokuVisible
    if (v?.board?.length) return frameFromVisible(v, size)
  }
  return frameFromVisible(undefined, size)
}

// fallback: 新游戏请写沙盘 adapt（arena.sandbox@1 顶层导出 live/replay）；board.frameFrom* 仅作降级，不再新增游戏分支。
function frameFromLiveState(frame: LiveStateFrame, size: number): ViewFrame {
  return frameFromVisible(frame, size)
}

export const gomokuBoard: BoardType = {
  board: 'gomoku',
  createRenderer: () => new GomokuRenderer(),
  frameFromLiveState,
  frameFromReplayTurn,
}
