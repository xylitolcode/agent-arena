// 对齐 docs/guides/06 Bot HTTP 契约（前端用于渲染/调试）

export interface ObservationYou {
  seat: number
  hp?: number
  pos?: [number, number]
  [key: string]: unknown
}

export interface Observation {
  tick: number
  you: ObservationYou
  visible: Record<string, unknown>
  legal_actions: string[]
  deadline_ms: number
}

export interface Action {
  action: string
  [key: string]: unknown
}
