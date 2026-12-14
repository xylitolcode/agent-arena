/**
 * 沙盘加载器（TASK-104，契约 arena.sandbox@1）。
 *
 * 平台从「board 类型库」升级为「沙盘容器」：游戏包可在 manifest.frontend.sandbox 声明
 * 自己的沙盘入口，平台按 descriptor.sandbox.url 动态 import，校验契约后适配成与 BoardType
 * 同形的渲染器；未声明或加载失败则回落内置 board 渲染，再失败显示「沙盘不可用」占位
 * （事件流 / 聊天在平台侧，不受影响）。
 *
 * 硬约束：动态 import 用 descriptor.sandbox.url 字段，别自己拼路径（见 GAME-DEV.md）。
 */
import type { BoardRenderer, BoardRenderOptions, GameViewDescriptor, ViewFrame } from './types'
import { getBoard } from './boards/registry'
import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'

export const SANDBOX_CONTRACT = 'arena.sandbox@1'

/** 游戏包沙盘实例需要实现的接口（mount/update/destroy 必需，seek 可选）。 */
interface SandboxInstance {
  mount(host: HTMLElement, ctx: BoardRenderOptions): void | Promise<void>
  update(frame: ViewFrame): void
  seek?(tick: number, frame?: ViewFrame): void
  /** 文案钩子（动作 / 分数 / 事件），见 arena.sandbox@1 契约；平台「有就用、没有就原样」。 */
  labels?: SandboxLabels
  destroy(): void
}

interface SandboxLabels {
  action?: (action: string) => string
  score?: string
  event?: (raw: string) => string | null
}

/**
 * 渲染层文案钩子（与 BoardLabels 同形，动作名统一叫 action）。
 * 平台页（LivePage 等）只消费这组函数，不 import 具体游戏 / board。
 */
export interface GameLabels {
  score?: string
  action?: (action: string) => string
  event?: (raw: string) => string | null
}

/** 传给沙盘 adapt 的上下文（raw 帧 → ViewFrame 归一用）。 */
export interface AdaptCtx {
  gameSlug: string
  gameVersion?: string
  /** 座位上限（manifest max_players）；真实入座数以 raw 帧为准，这里只作粗粒度提示 */
  seatCount: number
  /** 棋盘尺寸（descriptor.size）：grid/gomoku 归一时要，其余忽略。 */
  size: number
}

/**
 * 沙盘可选顶层导出 `adapt`：把 raw WS / 回放 turn 归一成 ViewFrame 的游戏知识归游戏包。
 * 认不出就 throw：加载器 catch 后尝试 board 兜底；P4 起内置 board 已删 frameFrom* 副本，最终由页面占位兜底。
 * adapt 缺省 = 行为零变化，走 board。
 */
export interface GameAdapt {
  live?(raw: unknown, ctx: AdaptCtx): ViewFrame
  replay?(rawTurn: unknown, ctx: AdaptCtx): ViewFrame
}

interface SandboxModule {
  contract?: string
  create?: () => SandboxInstance | Promise<SandboxInstance>
  labels?: SandboxLabels
  adapt?: GameAdapt
  default?: unknown
}

function pickSandbox(mod: SandboxModule): {
  factory: () => SandboxInstance | Promise<SandboxInstance>
  labels?: SandboxLabels
} | null {
  if (mod && mod.contract === SANDBOX_CONTRACT && typeof mod.create === 'function') {
    return { factory: () => mod.create!(), labels: mod.labels }
  }
  const def = mod?.default as SandboxModule | undefined
  if (def && def.contract === SANDBOX_CONTRACT && typeof def.create === 'function') {
    return { factory: () => def.create!(), labels: def.labels }
  }
  return null
}

/**
 * 自适应渲染器：优先沙盘；沙盘未声明/加载失败回落 board；board 也没有则占位「沙盘不可用」。
 * 平台（GameView）只认这个适配器，不直接碰 getBoard 或具体 board。
 */
class AdaptiveRenderer implements BoardRenderer {
  private inner: BoardRenderer | null = null
  private last: ViewFrame | null = null
  private disposed = false
  private readonly descriptor: GameViewDescriptor

  constructor(descriptor: GameViewDescriptor) {
    this.descriptor = descriptor
  }

  async mount(host: HTMLElement, opts: BoardRenderOptions): Promise<void> {
    const sb = this.descriptor.sandbox
    if (sb?.url) {
      try {
        const mod = (await import(/* @vite-ignore */ sb.url)) as SandboxModule
        const picked = pickSandbox(mod)
        if (!picked) throw new Error(`沙盘契约不匹配（需 ${SANDBOX_CONTRACT}）`)
        const instance = await picked.factory()
        if (typeof instance?.mount !== 'function') throw new Error('沙盘缺少 mount')
        if (this.disposed) {
          try {
            instance.destroy()
          } catch {
            /* ignore */
          }
          return
        }
        this.inner = {
          mount: (h, o) => instance.mount(h, o),
          update: (f) => instance.update(f),
          seek: instance.seek ? (tick) => instance.seek!(tick, this.last ?? undefined) : undefined,
          destroy: () => instance.destroy(),
        }
        await this.inner.mount(host, opts)
        if (this.last) this.inner.update(this.last)
        return
      } catch (err) {
        // 沙盘坏了不白屏：先回落 board，再没有就占位
        console.warn('[sandbox] 加载失败，回落 board 渲染', err)
      }
    }

    const board = getBoard(this.descriptor.board)
    if (board) {
      this.inner = board.createRenderer()
      await this.inner.mount(host, opts)
      if (this.last) this.inner.update(this.last)
      return
    }

    this.renderUnavailable(host)
  }

  update(frame: ViewFrame): void {
    this.last = frame
    this.inner?.update(frame)
  }

  seek(tick: number): void {
    this.inner?.seek?.(tick)
  }

  destroy(): void {
    this.disposed = true
    this.inner?.destroy()
    this.inner = null
  }

  private renderUnavailable(host: HTMLElement): void {
    host.innerHTML =
      '<div style="width:100%;min-height:200px;display:flex;align-items:center;justify-content:center;' +
      'color:#94a3b8;font-family:system-ui,sans-serif;font-size:13px">沙盘不可用（渲染器加载失败）</div>'
  }
}

/** 平台统一入口：按 descriptor 产出渲染器（沙盘 → board → 占位）。 */
export function createGameRenderer(descriptor: GameViewDescriptor): BoardRenderer {
  return new AdaptiveRenderer(descriptor)
}

/**
 * 这局能不能画：声明了沙盘，或 board 名命中平台 fallback 表。
 * 平台页开局的守卫只问这一句，不许自己拿 board 字面量判断——新游戏自带沙盘时 board 名可以是任意的。
 */
export function hasGameRenderer(descriptor: GameViewDescriptor): boolean {
  return Boolean(descriptor.sandbox?.url) || Boolean(getBoard(descriptor.board))
}

/**
 * 解析 descriptor 实际渲染层的文案钩子：沙盘优先（与渲染选择保持一致），
 * 沙盘未声明 / 契约不符 / 加载失败则回落 board；都没有返回 undefined（平台用默认文案）。
 * 只读沙盘模块的静态 labels，不创建实例，代价可忽略（模块由浏览器缓存）。
 */
export async function loadGameLabels(
  descriptor: GameViewDescriptor,
): Promise<GameLabels | undefined> {
  const sb = descriptor.sandbox
  if (sb?.url) {
    try {
      const mod = (await import(/* @vite-ignore */ sb.url)) as SandboxModule
      const picked = pickSandbox(mod)
      if (picked) {
        // labels 挂在 create() 返回的实例上（arena.sandbox@1 契约），需实例化后读取；
        // 兼顾个别模块顶层直接导出 labels 的写法。读完即销毁，不 mount。
        const inst = await picked.factory()
        const labels = inst?.labels ?? picked.labels
        try {
          inst?.destroy?.()
        } catch {
          /* ignore */
        }
        return labels
          ? { score: labels.score, action: labels.action, event: labels.event }
          : undefined
      }
    } catch (err) {
      console.warn('[sandbox] 文案钩子加载失败，回落 board', err)
    }
  }
  const board = getBoard(descriptor.board)
  if (!board) return undefined
  return { score: board.labels?.score, action: board.actionLabel, event: board.labels?.event }
}

/** 由 descriptor 组装 adapt 上下文。 */
export function buildAdaptCtx(descriptor: GameViewDescriptor): AdaptCtx {
  return {
    gameSlug: descriptor.slug,
    gameVersion: descriptor.version,
    seatCount: descriptor.maxPlayers ?? descriptor.minPlayers ?? 2,
    size: descriptor.size,
  }
}

/** 加载沙盘的 adapt（可选顶层导出）；无沙盘 / 无 adapt / 加载失败返回 null。 */
export async function loadGameAdapt(descriptor: GameViewDescriptor): Promise<GameAdapt | null> {
  const sb = descriptor.sandbox
  if (!sb?.url) return null
  try {
    const mod = (await import(/* @vite-ignore */ sb.url)) as SandboxModule
    const adapt = mod.adapt ?? (mod.default as SandboxModule | undefined)?.adapt
    if (adapt && (typeof adapt.live === 'function' || typeof adapt.replay === 'function')) return adapt
    return null
  } catch (err) {
    console.warn(`[sandbox] ${descriptor.slug} adapt 加载失败，回落 board`, err)
    return null
  }
}

/**
 * raw WS 帧 → ViewFrame：沙盘 adapt.live 优先；个别老 board 若仍实现 frameFromLiveState 则兜底（P4 后内置板已无此副本）。
 * adapt 抛错静默回落 + warn，页面不白屏。
 */
export function adaptViewFrameLive(
  descriptor: GameViewDescriptor,
  raw: LiveStateFrame,
  adapt: GameAdapt | null,
): ViewFrame | null {
  if (adapt?.live) {
    try {
      return adapt.live(raw, buildAdaptCtx(descriptor))
    } catch (err) {
      console.warn(`[sandbox] ${descriptor.slug} adapt.live 失败，尝试 board 兜底（P4 后内置板不再归一）`, err)
    }
  }
  const board = getBoard(descriptor.board)
  if (!board) return null
  try {
    return board.frameFromLiveState ? board.frameFromLiveState(raw, descriptor.size) : null
  } catch {
    return null
  }
}

/** 回放 turn → ViewFrame：沙盘 adapt.replay 优先；个别老 board 若仍实现 frameFromReplayTurn 则兜底（P4 后内置板已无此副本）。 */
export function adaptViewFrameReplay(
  descriptor: GameViewDescriptor,
  turn: ReplayTurn,
  adapt: GameAdapt | null,
): ViewFrame | null {
  if (adapt?.replay) {
    try {
      return adapt.replay(turn, buildAdaptCtx(descriptor))
    } catch (err) {
      console.warn(`[sandbox] ${descriptor.slug} adapt.replay 失败，尝试 board 兜底（P4 后内置板不再归一）`, err)
    }
  }
  const board = getBoard(descriptor.board)
  if (!board) return null
  try {
    return board.frameFromReplayTurn ? board.frameFromReplayTurn(turn, descriptor.size) : null
  } catch {
    return null
  }
}
