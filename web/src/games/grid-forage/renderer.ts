import type { GameMeta, GameRenderer } from '../types'
import type { GridFrame } from './types'

const DEFAULT_SIZE = 16
const TARGET_PX = 352

// 网格抢食 PixiJS 渲染器。live 与 replay 共用；只负责把 GridFrame 画出来。
// 棋盘边长从 GameMeta.gridSize 取（grid-forage 实际为 8×8），格宽按目标像素反算。
export class GridForageRenderer implements GameRenderer<GridFrame> {
  private app?: import('pixi.js').Application
  private g?: import('pixi.js').Graphics
  private ready = false
  private destroyed = false
  private lastFrame?: GridFrame
  private size = DEFAULT_SIZE
  private cell = Math.round(TARGET_PX / DEFAULT_SIZE)

  async mount(container: HTMLElement, meta: GameMeta): Promise<void> {
    this.size = meta.gridSize && meta.gridSize > 0 ? meta.gridSize : DEFAULT_SIZE
    this.cell = Math.max(18, Math.round(TARGET_PX / this.size))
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

  update(frame: GridFrame): void {
    this.lastFrame = frame
    if (this.ready) this.draw(frame)
  }

  seek(_turnIndex: number): void {
    // 回放由上层按 turn 派生帧后调用 update；此处无需额外处理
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

  private draw(frame: GridFrame): void {
    const g = this.g
    if (!g) return
    const n = this.size
    const cell = this.cell
    g.clear()
    g.rect(0, 0, n * cell, n * cell).fill(0x0b1220)
    for (let c = 0; c <= n; c++) g.moveTo(c * cell, 0).lineTo(c * cell, n * cell)
    for (let r = 0; r <= n; r++) g.moveTo(0, r * cell).lineTo(n * cell, r * cell)
    g.stroke({ width: 1, color: 0x1e293b, alpha: 0.9 })
    for (const [fx, fy] of frame.food) {
      g.circle(fx * cell + cell / 2, fy * cell + cell / 2, cell * 0.26).fill(0x34d399)
    }
    const colors = [0x60a5fa, 0xf472b6, 0xfbbf24, 0xa78bfa]
    for (const p of frame.players) {
      const color = colors[p.seat % colors.length]
      g.circle(p.pos[0] * cell + cell / 2, p.pos[1] * cell + cell / 2, cell * 0.34).fill(color)
    }
  }
}
