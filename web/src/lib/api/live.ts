import type {
  LiveEndFrame,
  LiveEventFrame,
  LiveServerFrame,
  LiveStateFrame,
} from './types'

/**
 * 真实 Live WS 订阅封装（对齐 docs/api/backend-api.md 第 6.2 节）。
 * 走同源：dev 下由 Vite 代理 /ws → 后端:8000，避免跨域。
 */
export interface LiveConnHandlers {
  onJoined?(seat: number): void
  onState?(frame: LiveStateFrame): void
  onEvent?(frame: LiveEventFrame): void
  onEnd?(frame: LiveEndFrame): void
  onError?(err: Event): void
  onClose?(code: number): void
}

export interface LiveConn {
  sendJoin(seat?: number): void
  close(): void
}

function resolveWsBase(): string {
  const explicit = import.meta.env.VITE_WS_BASE as string | undefined
  if (explicit) return explicit
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}`
}

export function connectLive(sessionId: string, handlers: LiveConnHandlers): LiveConn {
  const url = `${resolveWsBase()}/ws/live/${encodeURIComponent(sessionId)}`
  const ws = new WebSocket(url)
  let ended = false

  ws.onopen = () => {
    ws.send(JSON.stringify({ type: 'join', seat: 0 }))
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
        handlers.onJoined?.(frame.seat)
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
    sendJoin: (seat = 0) => {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'join', seat }))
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
