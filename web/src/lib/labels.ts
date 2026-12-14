/** 界面展示用的中文文案映射：内部标识只用于请求，不上屏。 */

const BOT_NAMES: Record<string, string> = {
  tier0_random: '随机',
  tier1_rule: '规则',
  tier2_heuristic: '启发',
  gomoku_random: '随机',
  gomoku_greedy: '贪心',
  gomoku_minimax: '极小极大',
  texas_random: '随机',
  texas_tight: '紧手',
  texas_aggressive: '激进',
  ddz_random: '随机',
  ddz_greedy: '贪心',
  ddz_planner: '手数规划',
}

export const DIFFICULTY_LABEL: Record<string, string> = {
  easy: '入门',
  medium: '初级',
  hard: '进阶',
}

export function friendlyBotName(name: string): string {
  // human 是座位规格里的占位 id，回放/观战里给个人话名字
  if (name === 'human') return '人类玩家'
  return BOT_NAMES[name] ?? name
}

export function outcomeLabel(outcome: string): string {
  switch (outcome) {
    case 'win':
      return '胜'
    case 'loss':
      return '负'
    case 'draw':
      return '和'
    default:
      return outcome
  }
}

export function buildStatusLabel(status: string): string {
  switch (status) {
    case 'built':
      return '已就绪'
    case 'failed':
      return '构建失败'
    case 'building':
      return '构建中'
    case 'queued':
      return '排队中'
    default:
      return status
  }
}

export function lifecycleLabel(status: string): string {
  switch (status) {
    case 'active':
      return '启用中'
    case 'retired':
      return '已退役'
    default:
      return status
  }
}

/** manifest backend.game_type → 人话。挑战者页靠它把「对战」和「评测」分开。 */
export function gameKindLabel(kind: string | null | undefined): string {
  switch (kind) {
    case 'interactive':
      return '对战'
    case 'submit_eval':
      return '评测'
    default:
      return kind ?? '—'
  }
}

/** manifest frontend.category → 人话。未知值原样返回，加新分类不必改这里。 */
const CATEGORY_LABEL: Record<string, string> = {
  card: '卡牌博弈',
  board: '棋类',
  grid: '实时网格',
  algo: '算法评测',
  other: '其他',
}

export function categoryLabel(category: string | null | undefined): string {
  if (!category) return CATEGORY_LABEL.other
  return CATEGORY_LABEL[category] ?? category
}

/** 分类徽章的配色，跟分类一一对应；未知分类回落中性灰。 */
export const CATEGORY_STYLE: Record<string, string> = {
  card: 'border-rose-500/40 bg-rose-500/10 text-rose-300',
  board: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
  grid: 'border-sky-500/40 bg-sky-500/10 text-sky-300',
  algo: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  other: 'border-border bg-muted/30 text-muted-foreground',
}

export function categoryStyle(category: string | null | undefined): string {
  return CATEGORY_STYLE[category ?? 'other'] ?? CATEGORY_STYLE.other
}

export function seatName(seat: number): string {
  // 两人局说先手/后手，三人以上（斗地主）直说座位号，别硬套先后手
  return seat === 0 ? '先手' : seat === 1 ? '后手' : `座位 ${seat}`
}

const DDZ_LABEL: Record<string, string> = {
  normal: '普通',
  spring: '春天',
  'anti-spring': '反春天',
}

/** 观战事件是后端英文串，这里翻成中文；未知格式原样返回。 */
export function translateEvent(raw: string): string {
  const ate = /^seat(\d+) ate food$/.exec(raw)
  if (ate) return `${seatName(Number(ate[1]))}吃到食物`
  const play = /^seat(\d+) plays (\S+)$/.exec(raw)
  if (play) return `${seatName(Number(play[1]))}落子 ${play[2]}`
  const hand = /^hand (\d+): (seat\d+(?:\/seat\d+)*) wins (-?\d+)(?: \(([\w-]+)\))?$/.exec(raw)
  if (hand) {
    const who = hand[2]
      .split('/')
      .map((s) => seatName(Number(s.replace('seat', ''))))
      .join(' / ')
    const tag = hand[4] ? `（${DDZ_LABEL[hand[4]] ?? hand[4]}）` : ''
    return `第 ${hand[1]} 局：${who} 赢 ${hand[3]}${tag}`
  }
  const win = /^seat(\d+) wins$/.exec(raw)
  if (win) return `${seatName(Number(win[1]))}获胜`
  if (raw === 'draw') return '和棋'
  return raw
}
