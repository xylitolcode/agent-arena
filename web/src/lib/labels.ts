/** 界面展示用的中文文案映射：内部标识只用于请求，不上屏。 */

// bot 名 / 座位名 / 事件翻译属于「游戏知识」，统一放渲染层；这里只再导出，
// 让平台页维持原有 import 路径（@/lib/labels）。
export { friendlyBotName, seatName, translateEvent } from '@/games/boards/labels'

export const DIFFICULTY_LABEL: Record<string, string> = {
  easy: '入门',
  medium: '初级',
  hard: '进阶',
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
