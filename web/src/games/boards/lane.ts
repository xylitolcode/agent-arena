import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'
import type { BoardRenderOptions, BoardRenderer, BoardType, ViewFrame } from '../types'
import type { MobaFrame, MobaHeroView, MobaStructureView } from './frames'

const DEFAULT_LENGTH = 21
// 【fallback 渲染器】仅在游戏未声明 sandbox 或沙盘加载失败时由平台回落使用；
// 新增游戏应自带 games/<slug>/sandbox/，不要再往这里加游戏专属逻辑。
const TEAM_COLOR = ['#38bdf8', '#fb7185']
const TEAM_DIM = ['#0c4a6e', '#7f1d1d']

// 动作码 → 中文（游戏招式文案属于渲染层，别写进平台页）
const LANE_ACTION_LABEL: Record<string, string> = {
  ADVANCE: '前压',
  RETREAT: '后撤',
  ATTACK: '攻击',
  STAY: '过',
}

type MobaVisible = {
  length?: number
  tick?: number
  max_ticks?: number
  heroes?: {
    seat: number
    team: number
    pos: number
    hp: number
    max_hp: number
    alive?: boolean
    respawn_in?: number
    damage?: number
  }[]
  structures?: { team: number; kind: string; pos: number; hp: number; max_hp: number }[]
  winner_team?: string | number | null
}

function toFrame(v: MobaVisible | undefined): MobaFrame | null {
  if (!v?.heroes?.length) return null
  const length = Number(v.length) > 1 ? Number(v.length) : DEFAULT_LENGTH
  const heroes: MobaHeroView[] = v.heroes.map((h) => ({
    seat: Number(h.seat),
    team: Number(h.team) || 0,
    pos: Number(h.pos) || 0,
    hp: Number(h.hp) || 0,
    maxHp: Number(h.max_hp) || 100,
    alive: h.alive ?? Number(h.hp) > 0,
    respawnIn: Number(h.respawn_in) || 0,
    damage: Number(h.damage) || 0,
  }))
  const structures: MobaStructureView[] = (v.structures ?? []).map((s) => ({
    team: Number(s.team) || 0,
    kind: s.kind === 'base' ? 'base' : 'tower',
    pos: Number(s.pos) || 0,
    hp: Number(s.hp) || 0,
    maxHp: Number(s.max_hp) || 1,
  }))
  const winner = v.winner_team
  return {
    length,
    tick: Number(v.tick) || 0,
    maxTicks: Number(v.max_ticks) || 0,
    heroes,
    structures,
    winnerTeam: winner === null || winner === undefined || winner === '' ? null : Number(winner),
  }
}

function esc(text: string): string {
  return text.replace(/[&<>"]/g, (ch) =>
    ch === '&' ? '&amp;' : ch === '<' ? '&lt;' : ch === '>' ? '&gt;' : '&quot;',
  )
}

function bar(hp: number, maxHp: number, color: string, width: number): string {
  const pct = Math.max(0, Math.min(100, (hp / Math.max(1, maxHp)) * 100))
  return (
    `<div style="width:${width}px;height:4px;border-radius:2px;background:#1e293b;overflow:hidden">` +
    `<div style="width:${pct}%;height:100%;background:${color}"></div></div>`
  )
}

class LaneRenderer implements BoardRenderer {
  private root?: HTMLElement
  private seatNames: Record<number, string> = {}
  private title = ''
  private teamNames: string[] = []

  mount(container: HTMLElement, opts: BoardRenderOptions): void {
    this.seatNames = opts.seatNames ?? {}
    this.title = opts.name ?? ''
    this.teamNames = opts.teamLabels ?? []
    const root = document.createElement('div')
    root.style.cssText = 'width:100%;min-width:560px;font-family:system-ui,sans-serif;color:#e2e8f0'
    container.appendChild(root)
    this.root = root
  }

  update(frame: ViewFrame): void {
    const moba = frame.extra?.moba as MobaFrame | undefined
    if (!moba || !this.root) return
    this.root.innerHTML = this.html(moba)
  }

  destroy(): void {
    if (this.root?.parentElement) this.root.parentElement.removeChild(this.root)
    this.root = undefined
  }

  private html(m: MobaFrame): string {
    const bases = m.structures.filter((s) => s.kind === 'base')
    const baseHp = (team: number) => bases.find((s) => s.team === team)?.hp ?? 0
    const winner =
      m.winnerTeam === null
        ? ''
        : `<span style="color:${TEAM_COLOR[m.winnerTeam]};font-weight:600">${esc(
            this.teamNames[m.winnerTeam] ?? `队伍 ${m.winnerTeam + 1}`,
          )}获胜</span>`
    const head =
      `<div style="display:flex;gap:16px;align-items:center;padding:8px 12px;font-size:12px;color:#94a3b8">` +
      `<span style="color:#e2e8f0;font-weight:600">${esc(this.title)}</span>` +
      `<span>tick ${m.tick}${m.maxTicks ? '/' + m.maxTicks : ''}</span>` +
      `<span style="color:${TEAM_COLOR[0]}">蓝方基地 ${baseHp(0)}</span>` +
      `<span style="color:${TEAM_COLOR[1]}">红方基地 ${baseHp(1)}</span>` +
      `<span style="margin-left:auto">${winner}</span>` +
      `</div>`

    const track =
      `<div style="position:absolute;left:38px;right:38px;top:50%;height:10px;transform:translateY(-50%);` +
      `border-radius:5px;background:linear-gradient(90deg,#1d4ed8aa,#33415555,#be123caa)"></div>`

    const pct = (pos: number) => (pos / Math.max(1, m.length - 1)) * 100
    const structures = m.structures
      .map((s) => {
        const color = TEAM_COLOR[s.team] ?? '#94a3b8'
        if (s.kind === 'base') {
          const dim = s.hp <= 0 ? 0.25 : 1
          return (
            `<div style="position:absolute;left:${pct(s.pos)}%;top:50%;transform:translate(-50%,-50%);` +
            `display:flex;flex-direction:column;align-items:center;gap:4px;opacity:${dim}">` +
            `<div style="font-size:10px;color:${color}">${s.hp}</div>` +
            bar(s.hp, s.maxHp, color, 34) +
            `<div style="width:28px;height:76px;border-radius:6px;background:${color};` +
            `box-shadow:0 0 12px ${color}55;border:2px solid ${TEAM_DIM[s.team] ?? '#1e293b'}"></div>` +
            `</div>`
          )
        }
        const dim = s.hp <= 0 ? 0.2 : 1
        return (
          `<div style="position:absolute;left:${pct(s.pos)}%;top:50%;transform:translate(-50%,-50%);` +
          `display:flex;flex-direction:column;align-items:center;gap:3px;opacity:${dim}">` +
          `<div style="font-size:10px;color:${color}">${s.hp}</div>` +
          bar(s.hp, s.maxHp, color, 22) +
          `<div style="width:14px;height:52px;border-radius:3px;background:${color};` +
          `border:2px solid ${TEAM_DIM[s.team] ?? '#1e293b'}"></div>` +
          `</div>`
        )
      })
      .join('')

    const heroes = m.heroes
      .map((h, idx) => {
        const color = TEAM_COLOR[h.team] ?? '#94a3b8'
        const matesBefore = m.heroes
          .slice(0, idx)
          .filter((x) => x.team === h.team)
          .length
        const offset = matesBefore === 0 ? '- 30px' : '+ 34px'
        const name = this.seatNames[h.seat] ?? `${h.seat + 1}号`
        const short = name.length > 8 ? `${name.slice(0, 7)}…` : name
        const dead = !h.alive || h.hp <= 0
        const body = dead
          ? `<div style="width:30px;height:30px;border-radius:50%;border:2px dashed ${color};` +
            `display:flex;align-items:center;justify-content:center;font-size:9px;color:${color}">` +
            `${h.respawnIn || 0}</div>`
          : `<div style="width:30px;height:30px;border-radius:50%;background:${color};` +
            `display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;` +
            `color:#04121f;box-shadow:0 0 10px ${color}88">${h.seat + 1}</div>`
        return (
          `<div style="position:absolute;left:${pct(h.pos)}%;top:calc(50% ${offset});` +
          `transform:translate(-50%,-50%);display:flex;flex-direction:column;align-items:center;gap:2px;` +
          `opacity:${dead ? 0.55 : 1}">` +
          bar(h.hp, h.maxHp, color, 40) +
          body +
          `<div style="font-size:10px;color:#cbd5e1;max-width:64px;white-space:nowrap;overflow:hidden;` +
          `text-overflow:ellipsis">${esc(short)}</div>` +
          `</div>`
        )
      })
      .join('')

    return (
      head +
      `<div style="position:relative;height:210px;margin:0 6px 8px;border-radius:8px;` +
      `background:radial-gradient(circle at 50% 50%,#111c2f 0%,#0b1220 75%);overflow:hidden">` +
      track +
      structures +
      heroes +
      `</div>`
    )
  }
}

// fallback: 新游戏请写沙盘 adapt（arena.sandbox@1 顶层导出 live/replay）；board.frameFrom* 仅作降级，不再新增游戏分支。
function frameFromLiveState(frame: LiveStateFrame, size: number): ViewFrame {
  const moba = toFrame(frame as unknown as MobaVisible)
  return { size, players: [], food: [], extra: { moba: moba ?? undefined } }
}

function frameFromReplayTurn(turn: ReplayTurn, size: number): ViewFrame {
  for (const o of turn.obs ?? []) {
    const moba = toFrame(o.visible as unknown as MobaVisible)
    if (moba) return { size, players: [], food: [], extra: { moba } }
  }
  return { size, players: [], food: [] }
}

export const laneBoard: BoardType = {
  board: 'lane',
  createRenderer: () => new LaneRenderer(),
  frameFromLiveState,
  frameFromReplayTurn,
  actionLabel: (a) => LANE_ACTION_LABEL[a] ?? a,
  labels: { score: '得分' },
}
