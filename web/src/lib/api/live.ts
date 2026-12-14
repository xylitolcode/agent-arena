import type {
  LiveEndFrame,
  LiveEventFrame,
  LiveServerFrame,
  LiveStateFrame,
  LiveTurnFrame,
} from './types'

/**
 * 真实 Live WS 订阅封装（对齐 docs/api/backend-api.md 第 6.2 节）。
 * 走同源：dev 下由 Vite 代理 /ws → 后端:8000，避免跨域。
 */
export interface LiveConnHandlers {
  /** role='player' 时后端会认领一个 human 席位，seat 以回包为准 */
  onJoined?(seat: number, role: 'player' | 'viewer'): void
  /** 轮到我出招：带盘面 + legal_actions，前端停表等人点 */
  onYourTurn?(frame: LiveTurnFrame): void
  onState?(frame: LiveStateFrame): void
  onEvent?(frame: LiveEventFrame): void
  onEnd?(frame: LiveEndFrame): void
  onError?(err: Event): void
  onClose?(code: number): void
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

export function connectLive(
  sessionId: string,
  handlers: LiveConnHandlers,
  role: 'player' | 'viewer' = 'viewer',
): LiveConn {
  const url = `${resolveWsBase()}/ws/live/${encodeURIComponent(sessionId)}`
  const ws = new WebSocket(url)
  let ended = false

  ws.onopen = () => {
    // 不点名座位：默认观众只看公共盘面，座位私有信息（牌类底牌）不下发。
    // 要「以某座位视角看」时才显式发 seat。
    ws.send(JSON.stringify({ type: 'join', role }))
  }

  ws.onmessage = (ev) => {
    let frame: LiveServerFrame
    try {
      frame = JSON.parse(String(ev.data)) as LiveServerFrame
    } catch {
      return
    }
    switch (frame.type) {
      case 'joined':
        handlers.onJoined?.(frame.seat, frame.role === 'player' ? 'player' : 'viewer')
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
    }
  }

  ws.onerror = (err) => {
    if (!ended) handlers.onError?.(err)
  }

  ws.onclose = (ev) => {
    handlers.onClose?.(ev.code)
  }

  return {
    sendJoin: (seat = 0, r: 'player' | 'viewer' = role) => {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'join', seat, role: r }))
    },
    sendAction: (action: string) => {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'action', action }))
    },
    close: () => {
      try {
        if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'leave' }))
        ws.close()
      } catch {
        /* ignore */
      }
    },
  }
}
