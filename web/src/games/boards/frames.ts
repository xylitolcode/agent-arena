/**
 * 游戏专属的可视帧结构（牌桌 / 斗地主 / 推塔）。
 *
 * 这些是「游戏知识」，住在渲染层（games/boards），由对应渲染器解释。
 * 平台层的 ViewFrame 只把它们的实例塞进 opaque 的 extra，不 import、不解读。
 */

/** 牌桌类（board=poker）一个座位的公共信息。 */
export interface PokerSeatView {
  seat: number
  stack: number
  /** 本街已下注 */
  bet: number
  folded: boolean
  allin: boolean
  /** 已知底牌：摊牌后、回放、或本人视角 */
  cards: string[]
}

export interface PokerFrame {
  /** 公共牌 0..5 张，形如 "As" */
  board: string[]
  pot: number
  /** 0 翻前 1 翻牌 2 转牌 3 河牌 4 摊牌 */
  street: number
  streetName: string
  handNo: number
  /** 庄家位，-1 表示无 */
  button: number
  /** 该谁说话 */
  toAct: number | null
  seats: PokerSeatView[]
  lastResult?: { label?: string; winners?: number[]; deltas?: number[] } | null
}

/** 斗地主类（board=doudizhu）一个座位的公开信息。 */
export interface DdzSeatView {
  seat: number
  /** landlord | farmer | ""（还没定地主） */
  role: string
  cardsLeft: number
  played: number
  /** 累计积分 */
  score: number
}

export interface DdzFrame {
  /** bid 叫分 / play 出牌 / over 本局结算 */
  phase: string
  handNo: number
  landlord: number
  base: number
  mult: number
  bid: number
  toAct: number | null
  /** 底牌 3 张（定地主后公开） */
  bottom: string[]
  seats: DdzSeatView[]
  lastPlay?: { seat: number; cards: string[]; type: string } | null
  lastResult?: { winners?: number[]; label?: string; deltas?: number[]; mult?: number } | null
  /** 已知手牌：实时只有自己，回放里是三家 */
  hands: Record<number, string[]>
  /** 当前视角座位 */
  you: number
}

/** 推塔类（board=lane）的一个英雄。 */
export interface MobaHeroView {
  seat: number
  team: number
  pos: number
  hp: number
  maxHp: number
  alive: boolean
  respawnIn: number
  damage: number
}

/** 推塔类（board=lane）的一座建筑：塔或基地。 */
export interface MobaStructureView {
  team: number
  kind: 'tower' | 'base'
  pos: number
  hp: number
  maxHp: number
}

export interface MobaFrame {
  length: number
  tick: number
  maxTicks: number
  heroes: MobaHeroView[]
  structures: MobaStructureView[]
  /** 获胜队伍 0/1，未终局为 null */
  winnerTeam: number | null
}
