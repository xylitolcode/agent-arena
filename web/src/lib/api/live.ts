import type {
  ChatMessage,
  LiveCastFrame,
  LiveEndFrame,
  LiveEventFrame,
  LivePatchFrame,
  LiveServerFrame,
  LiveStateFrame,
  LiveTurnFrame,
} from './types'

/**
 * 真实 Live WS 订阅封装（对齐 docs/api/backend-api.md 第 6.2 节）。
 * 走同源：dev 下由 Vite 代理 /ws → 后端:8000，避免跨域。
 *
 * 重连语义：服务端在每次新连接 `join` 后都会立即推一份「当前快照」state 帧，
 * 所以断线重连只需要重开 WS、重新 join，就能续到最新 tick（不需要自报 since）。
 */
export type LiveConnState = 'connecting' | 'open' | 'reconnecting' | 'closed'

export interface LiveJoinInfo {
  claimed: boolean
  /** 房间还没全员 ready，这条连接先挂着等开局 */
  waiting: boolean
  /** 还差哪几个座位没 ready */
  waitingSeats: number[]
}

export interface LiveConnHandlers {
  /** role='player' 时后端会认领一个 human 席位，seat 以回包为准 */
  onJoined?(seat: number, role: 'player' | 'viewer', info: LiveJoinInfo): void
  /** 轮到我出招：带盘面 + legal_actions，前端停表等人点 */
  onYourTurn?(frame: LiveTurnFrame): void
  onState?(frame: LiveStateFrame): void
  onEvent?(frame: LiveEventFrame): void
  onEnd?(frame: LiveEndFrame): void
  /** 对局内聊天增量帧（公屏/队内/私聊，服务端按可见范围推送） */
  onChat?(frame: ChatMessage): void
  /** 增量状态帧（join 带 patch:true 才有）：合并 set 到本地 state */
  onPatch?(frame: LivePatchFrame): void
  /** 解说席公开解说帧（agent 以只读旁听座发言，广播给所有订阅者） */
  onCast?(frame: LiveCastFrame): void
  /** 服务端主动拒绝（如该游戏 spectate=false 的 spectate_disabled）；此后连接关闭且不再重连。 */
  onServerError?(reason: string, detail?: string): void
  onError?(err: Event): void
  onClose?(code: number): void
  /** 连接状态变化（含重连次数），页面据此显示「重连中…」等 */
  onConnectionState?(state: LiveConnState, attempt: number): void
}

export interface LiveConnOptions {
  role?: 'player' | 'viewer'
  /** 显式点名座位（以某座位视角看，含私有信息）；不传=看公共盘面 */
  seat?: number
  /** 网页游客身份（X-Guest-Id）。role=player 坐回大厅已认领的 human 座时要带，服务端校验归属 */
  guest?: string
  /** 断线自动重连（默认 false）；重连后服务端推送当前快照 */
  autoReconnect?: boolean
  /** 单次最大重连退避（毫秒，默认 4000） */
  maxDelayMs?: number
  /** 增量帧模式：join 带 patch:true，服务端首帧全量后发 patch */
  patch?: boolean
}

export interface LiveConn {
  sendJoin(seat?: number, role?: 'player' | 'viewer'): void
  /** 出招；accepted=false 表示不是我的回合或动作非法 */
  sendAction(action: string): void
  close(): void
}

function resolveWsBase(): string {
  const explicit = import.meta.env.VITE_WS_BASE as string | undefined
  if (explicit) return explicit
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}`
}

function openLive(sessionId: string, handlers: LiveConnHandlers, opts: LiveConnOptions): LiveConn {
  const role = opts.role ?? 'viewer'
  const auto = opts.autoReconnect ?? false
  const maxDelay = opts.maxDelayMs ?? 4000
  let ws: WebSocket | null = null
  let closedByUser = false
  let ended = false
  let attempt = 0
  let timer: number | null = null

  const dispatch = (frame: LiveServerFrame) => {
    const raw = frame as unknown as { type: string; reason?: string; detail?: string }
    if (raw.type === 'error' && raw.reason) {
      // 开闸拒绝（如观战未开）：直接关断并停止自动重连，别当网络断线。
      closedByUser = true
      handlers.onServerError?.(raw.reason, raw.detail)
      handlers.onConnectionState?.('closed', attempt)
      try {
        ws?.close()
      } catch {
        /* ignore */
      }
      return
    }
    switch (frame.type) {
      case 'joined':
        handlers.onJoined?.(frame.seat, frame.role === 'player' ? 'player' : 'viewer', {
          claimed: frame.claimed ?? false,
          waiting: frame.waiting ?? false,
          waitingSeats: frame.waiting_seats ?? [],
        })
        break
      case 'your_turn':
        handlers.onYourTurn?.(frame)
        break
      case 'state':
        handlers.onState?.(frame)
        break
      case 'event':
        handlers.onEvent?.(frame)
        break
      case 'end':
        ended = true
        handlers.onEnd?.(frame)
        break
      case 'chat':
        handlers.onChat?.(frame as ChatMessage)
        break
      case 'patch':
        handlers.onPatch?.(frame as LivePatchFrame)
        break
      case 'cast':
        handlers.onCast?.(frame as LiveCastFrame)
        break
    }
  }

  const connect = () => {
    if (closedByUser) return
    handlers.onConnectionState?.(attempt === 0 ? 'connecting' : 'reconnecting', attempt)
    const socket = new WebSocket(`${resolveWsBase()}/ws/live/${encodeURIComponent(sessionId)}`)
    ws = socket

    socket.onopen = () => {
      attempt = 0
      handlers.onConnectionState?.('open', 0)
      // 不点名座位：默认观众只看公共盘面；要「以某座位视角看」时才显式发 seat。
      const join: Record<string, unknown> = { type: 'join', role }
      if (opts.seat !== undefined) join.seat = opts.seat
      if (opts.guest) join.guest = opts.guest
      if (opts.patch) join.patch = true
      socket.send(JSON.stringify(join))
    }

    socket.onmessage = (ev) => {
      let frame: LiveServerFrame
      try {
        frame = JSON.parse(String(ev.data)) as LiveServerFrame
      } catch {
        return
      }
      dispatch(frame)
    }

    socket.onerror = (err) => {
      if (!ended && !closedByUser) handlers.onError?.(err)
    }

    socket.onclose = (ev) => {
      handlers.onClose?.(ev.code)
      if (ended || closedByUser || !auto) {
        handlers.onConnectionState?.('closed', attempt)
        return
      }
      // 指数退避重连（0.5s→1s→2s→4s 封顶）
      attempt += 1
      const delay = Math.min(maxDelay, 500 * 2 ** Math.min(attempt - 1, 4))
      handlers.onConnectionState?.('reconnecting', attempt)
      timer = window.setTimeout(connect, delay)
    }
  }

  connect()

  return {
    sendJoin(seat = 0, r: 'player' | 'viewer' = role) {
      if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'join', seat, role: r }))
    },
    sendAction(action: string) {
      if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'action', action }))
    },
    close() {
      closedByUser = true
      if (timer !== null) window.clearTimeout(timer)
      try {
        if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'leave' }))
        ws?.close()
      } catch {
        /* ignore */
      }
    },
  }
}

/** 一次性连接（不自动重连），保持旧用法。 */
export function connectLive(
  sessionId: string,
  handlers: LiveConnHandlers,
  role: 'player' | 'viewer' = 'viewer',
): LiveConn {
  return openLive(sessionId, handlers, { role })
}

/** 带断线自动重连的连接（观战页默认用它）。 */
export function connectLiveResilient(
  sessionId: string,
  handlers: LiveConnHandlers,
  opts: LiveConnOptions = {},
): LiveConn {
  return openLive(sessionId, handlers, { ...opts, autoReconnect: opts.autoReconnect ?? true })
}
