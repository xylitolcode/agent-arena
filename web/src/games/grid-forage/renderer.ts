import type { GameMeta, GameRenderer } from '../types'
import type { GridFrame } from './types'

const COLS = 16
const ROWS = 16
const CELL = 22

// 网格抢食 PixiJS 渲染器。live 与 replay 共用；只负责把 GridFrame 画出来。
export class GridForageRenderer implements GameRenderer<GridFrame> {
  private app?: import('pixi.js').Application
  private g?: import('pixi.js').Graphics
  private ready = false
  private destroyed = false
  private lastFrame?: GridFrame

  async mount(container: HTMLElement, _meta: GameMeta): Promise<void> {
    const PIXI = await import('pixi.js')
    if (this.destroyed) return
    const app = new PIXI.Application()
    await app.init({
      width: COLS * CELL,
      height: ROWS * CELL,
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
    g.clear()
    g.rect(0, 0, COLS * CELL, ROWS * CELL).fill(0x0b1220)
    for (let c = 0; c <= COLS; c++) g.moveTo(c * CELL, 0).lineTo(c * CELL, ROWS * CELL)
    for (let r = 0; r <= ROWS; r++) g.moveTo(0, r * CELL).lineTo(COLS * CELL, r * CELL)
    g.stroke({ width: 1, color: 0x1e293b, alpha: 0.9 })
    for (const [fx, fy] of frame.food) {
      g.circle(fx * CELL + CELL / 2, fy * CELL + CELL / 2, CELL * 0.26).fill(0x34d399)
    }
    const colors = [0x60a5fa, 0xf472b6, 0xfbbf24, 0xa78bfa]
    for (const p of frame.players) {
      const color = colors[p.seat % colors.length]
      g.circle(p.pos[0] * CELL + CELL / 2, p.pos[1] * CELL + CELL / 2, CELL * 0.34).fill(color)
    }
  }
}
