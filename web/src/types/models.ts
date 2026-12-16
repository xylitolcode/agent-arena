// 仍被引用的联合类型：对局结局 / 回放可见性。
// 早期目标模型里的 User / Game / Bot 等接口已被 lib/api/types.ts 的真实 DTO 取代，
// 旧身份口径（handle 等）一并清掉，这里只保留仍在使用的枚举，避免误导。

export type SeatOutcome =
  | 'win'
  | 'loss'
  | 'draw'
  | 'timeout'
  | 'crash'
  | 'disqualified'

export type ReplayVisibility = 'public' | 'participants_only'
