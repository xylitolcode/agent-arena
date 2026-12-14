/**
 * 渲染层文案：bot id → 短中文、系统内置基线清单、后端事件串 → 中文。
 *
 * 这些是「游戏知识」，住在渲染层；平台页只通过 @/lib/labels 的再导出间接使用，
 * 不再把具体档位 id / 事件正则写进平台层（GAME-DEV.md 硬约束）。
 */

// 兜底：榜单/对手的名字以后端下发的 manifest label 为准（转正上来的基线这里没有条目，
// 这张表只管老的内置 id 和离线回放场景）。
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

/** 系统内置基线档位（挑战者页「系统内置机器人」卡片展示用）。 */
export const BASELINE_BOTS = ['tier0_random', 'tier1_rule', 'tier2_heuristic']

export function friendlyBotName(name: string): string {
  // human 是座位规格里的占位 id，回放/观战里给个人话名字
  if (name === 'human') return '人类玩家'
  return BOT_NAMES[name] ?? name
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
