import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'
import type { BoardRenderer, BoardRenderOptions, BoardType, ViewFrame } from '../types'
import type { PokerFrame } from './frames'

/**
 * 牌桌渲染器（board=poker）。DOM 而不是 WebGL：牌面是文字+花色符号，
 * 用 DOM 能直接借字体排印，比在 canvas 里画字清楚得多。
 *
 * 只认 ViewFrame.extra.poker 里那点公共信息（公共牌、底池、各座筹码/下注/弃牌状态），
 * 底牌只在两种情况下出现：摊牌后（players[].cards）或回放里各座 obs.private。
 */

type Suit = 's' | 'h' | 'd' | 'c'
// 【fallback 渲染器】仅在游戏未声明 sandbox 或沙盘加载失败时由平台回落使用；
// 新增游戏应自带 games/<slug>/sandbox/，不要再往这里加游戏专属逻辑。

// 动作码 → 中文（德州招式文案属于渲染层，别写进平台页）
const POKER_ACTION_LABEL: Record<string, string> = {
  FOLD: '弃牌',
  CHECK: '过牌',
  CALL: '跟注',
  'RAISE:min': '最小加注',
  'RAISE:half': '半池加注',
  'RAISE:pot': '一池加注',
  'RAISE:allin': '全下',
  STAY: '过',
}

const SUIT_GLYPH: Record<Suit, string> = { s: '♠', h: '♥', d: '♦', c: '♣' }
const SUIT_RED: Record<Suit, boolean> = { s: false, h: true, d: true, c: false }
const STREET_NAME = ['翻前', '翻牌', '转牌', '河牌', '摊牌']
// 引擎给的 street_name 是英文，渲染前统一成中文
const STREET_ALIAS: Record<string, string> = {
  preflop: '翻前',
  flop: '翻牌',
  turn: '转牌',
  river: '河牌',
  showdown: '摊牌',
}

function streetLabel(pk: { street: number; streetName: string }): string {
  const raw = (pk.streetName || '').trim().toLowerCase()
  return STREET_ALIAS[raw] ?? pk.streetName ?? STREET_NAME[pk.street] ?? ''
}

const CSS = `
.pk-root{position:relative;width:620px;max-width:100%;aspect-ratio:3/2;container-type:inline-size;
  font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:#e9f1ec;user-select:none}
.pk-felt{position:absolute;inset:4%;border-radius:50%/46%;
  background:radial-gradient(ellipse at 50% 38%,var(--felt1) 0%,var(--felt2) 52%,var(--felt3) 100%);
  box-shadow:inset 0 0 0 2px var(--gold-soft),inset 0 0 60px rgba(0,0,0,.55),0 10px 30px rgba(0,0,0,.45)}
.pk-rail{position:absolute;inset:4%;border-radius:50%/46%;pointer-events:none;
  box-shadow:inset 0 0 0 10px #2a1a12,inset 0 0 0 12px var(--gold-soft)}
.pk-center{position:absolute;left:50%;top:42%;transform:translate(-50%,-50%);
  display:flex;flex-direction:column;align-items:center;gap:2.2cqw;width:78%}
.pk-boardrow{display:flex;gap:1.2cqw;justify-content:center;align-items:flex-end}
.pk-meta{display:flex;align-items:center;gap:1.6cqw;font-size:clamp(9px,2.3cqw,13px);
  color:#cfe3d8;letter-spacing:.02em}
.pk-pot{color:var(--cream);font-weight:600}
.pk-seat{position:absolute;transform:translate(-50%,-50%);display:flex;flex-direction:column;
  align-items:center;gap:.9cqw;min-width:16cqw}
.pk-plate{display:flex;flex-direction:column;align-items:center;gap:.2cqw;
  padding:.9cqw 1.6cqw;border-radius:1.4cqw;background:rgba(4,18,14,.72);
  border:1px solid var(--gold-soft);white-space:nowrap;max-width:30cqw}
.pk-name{font-size:clamp(9px,2.4cqw,13px);font-weight:600;letter-spacing:.01em;
  overflow:hidden;text-overflow:ellipsis;max-width:100%}
.pk-stack{font-size:clamp(8px,2.1cqw,12px);color:#9fd0b8;font-variant-numeric:tabular-nums}
.pk-line{display:flex;align-items:baseline;gap:.7cqw;line-height:1}
.pk-seat.pk-turn .pk-plate{border-color:#f4e7c3;box-shadow:0 0 0 1px rgba(244,231,195,.5),0 0 14px rgba(244,231,195,.28)}
.pk-seat.pk-fold{opacity:.42}
.pk-seat.pk-win .pk-plate{border-color:#7ee2a8;box-shadow:0 0 18px rgba(126,226,168,.45)}
.pk-cards{display:flex;gap:.6cqw;align-items:flex-end}
.pk-card{position:relative;border-radius:.9cqw;background:linear-gradient(180deg,#fff,#e9ecef);
  box-shadow:0 1px 3px rgba(0,0,0,.45);display:flex;flex-direction:column;align-items:center;
  justify-content:center;line-height:1;color:#15181b}
.pk-card.pk-back{background:repeating-linear-gradient(45deg,#1b3b6f 0 4px,#24478a 4px 8px);
  box-shadow:inset 0 0 0 1px rgba(155,192,240,.4),0 1px 3px rgba(0,0,0,.45)}
.pk-card.pk-board{width:7.4cqw;height:10.4cqw;font-size:3.2cqw}
.pk-card.pk-seat-card{width:5.6cqw;height:7.9cqw;font-size:2.6cqw}
.pk-card .pk-r{font-weight:700}
.pk-card .pk-s{font-size:.86em;margin-top:.06em}
.pk-card.pk-red{color:#c02942}
.pk-bet{position:absolute;transform:translate(-50%,-50%);
  display:flex;align-items:center;gap:.5cqw;padding:.45cqw 1.1cqw;border-radius:99px;
  background:rgba(4,18,14,.8);border:1px solid rgba(216,180,90,.35);
  font-size:clamp(8px,2cqw,11px);color:#f4e7c3;font-variant-numeric:tabular-nums}
.pk-bet::before{content:"";width:1.1cqw;height:1.1cqw;border-radius:50%;
  background:#d24a58;box-shadow:inset 0 0 0 1px rgba(255,255,255,.35)}
.pk-btn{position:absolute;transform:translate(50%,50%);width:3.6cqw;height:3.6cqw;border-radius:50%;
  display:flex;align-items:center;justify-content:center;background:var(--cream);color:#123a2c;
  font-size:clamp(7px,1.7cqw,10px);font-weight:700;box-shadow:0 2px 6px rgba(0,0,0,.5);z-index:2}
.pk-tag{position:absolute;transform:translate(-50%,-50%);padding:.3cqw 1cqw;border-radius:99px;
  font-size:clamp(7px,1.8cqw,10px);font-weight:600;white-space:nowrap}
.pk-tag.pk-allin{background:rgba(244,166,60,.18);color:#f4a63c;border:1px solid rgba(244,166,60,.5)}
.pk-result{padding:.6cqw 1.8cqw;border-radius:99px;background:rgba(4,18,14,.55);
  border:1px solid var(--gold-soft);font-size:clamp(8px,2.1cqw,12px);
  color:var(--cream);white-space:nowrap;max-width:100%;overflow:hidden;text-overflow:ellipsis}
.pk-result:empty{display:none}
.pk-holeown{position:absolute;left:50%;bottom:-2%;transform:translateX(-50%);
  display:flex;gap:.8cqw}
.pk-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
  font-size:clamp(9px,2.4cqw,13px);color:#93b6a5}
`

function cardEl(code: string, size: 'board' | 'seat'): string {
  const rank = code.slice(0, -1)
  const suit = code.slice(-1) as Suit
  const label = rank === 'T' ? '10' : rank
  const red = SUIT_RED[suit] ? ' pk-red' : ''
  return `<div class="pk-card ${size === 'board' ? 'pk-board' : 'pk-seat-card'}${red}">
    <span class="pk-r">${label}</span><span class="pk-s">${SUIT_GLYPH[suit]}</span></div>`
}

function backEl(): string {
  return '<div class="pk-card pk-back pk-seat-card"></div>'
}

interface Rgb {
  r: number
  g: number
  b: number
}

function parseHex(hex: string | undefined, fallback: Rgb): Rgb {
  const m = /^#?([0-9a-fA-F]{6})$/.exec((hex ?? '').trim())
  if (!m) return fallback
  const v = parseInt(m[1], 16)
  return { r: (v >> 16) & 255, g: (v >> 8) & 255, b: v & 255 }
}

function mix(c: Rgb, target: Rgb, t: number): string {
  const f = (k: 'r' | 'g' | 'b') => Math.round(c[k] + (target[k] - c[k]) * t)
  return `rgb(${f('r')},${f('g')},${f('b')})`
}

/** 牌桌配色完全来自 manifest：board 是毡面基色，primary 是金属高光。 */
function feltVars(boardHex?: string, primaryHex?: string): Record<string, string> {
  const base = parseHex(boardHex, { r: 18, g: 58, b: 44 })
  const gold = parseHex(primaryHex, { r: 216, g: 180, b: 90 })
  const white = { r: 255, g: 255, b: 255 }
  const black = { r: 0, g: 0, b: 0 }
  return {
    '--felt1': mix(base, white, 0.16),
    '--felt2': base ? `rgb(${base.r},${base.g},${base.b})` : 'rgb(18,58,44)',
    '--felt3': mix(base, black, 0.55),
    '--gold-soft': `rgba(${gold.r},${gold.g},${gold.b},.32)`,
    '--cream': mix(gold, white, 0.72),
  }
}

function esc(s: string): string {
  return s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string)
}

class PokerRenderer implements BoardRenderer {
  private stage?: HTMLElement
  private ready = false
  private destroyed = false
  private lastFrame?: ViewFrame
  private names: Record<number, string> = {}

  mount(container: HTMLElement, opts: BoardRenderOptions): void {
    this.names = opts.seatNames ?? {}
    container.innerHTML = ''
    const style = document.createElement('style')
    style.textContent = CSS
    const root = document.createElement('div')
    root.className = 'pk-root'
    for (const [k, v] of Object.entries(feltVars(opts.style.board, opts.style.primary))) {
      root.style.setProperty(k, v)
    }
    root.innerHTML = `
      <div class="pk-felt"></div>
      <div class="pk-center">
        <div class="pk-boardrow"></div>
        <div class="pk-meta"><span class="pk-street"></span><span class="pk-pot"></span></div>
        <div class="pk-result"></div>
      </div>
      <div class="pk-seats"></div>
      <div class="pk-wait">等待牌局开始…</div>`
    container.appendChild(style)
    container.appendChild(root)
    this.stage = root
    this.ready = true
    if (this.lastFrame) this.draw(this.lastFrame)
  }

  update(frame: ViewFrame): void {
    this.lastFrame = frame
    if (this.ready) this.draw(frame)
  }

  destroy(): void {
    this.destroyed = true
    this.ready = false
    this.stage = undefined
  }

  private draw(frame: ViewFrame): void {
    const root = this.stage
    if (!root || this.destroyed) return
    const wait = root.querySelector('.pk-wait') as HTMLElement | null
    const pk = frame.extra?.poker as PokerFrame | undefined
    if (!pk) {
      if (wait) wait.style.display = 'flex'
      return
    }
    if (wait) wait.style.display = 'none'

    const n = Math.max(1, pk.seats.length)
    const boardRow = root.querySelector('.pk-boardrow') as HTMLElement
    const streetEl = root.querySelector('.pk-street') as HTMLElement
    const potEl = root.querySelector('.pk-pot') as HTMLElement
    const seatsEl = root.querySelector('.pk-seats') as HTMLElement

    // 公共牌：5 个位，未发的留空位，视觉上不跳
    const board = pk.board ?? []
    boardRow.innerHTML = board.slice(0, 5).map((c) => cardEl(c, 'board')).join('')
    const streetName = streetLabel(pk)
    // 内核 hand_no 从 0 起，对外显示成人话的 1 起
    streetEl.textContent = [
      Number.isFinite(pk.handNo) ? `第 ${pk.handNo + 1} 手` : '',
      streetName,
    ]
      .filter(Boolean)
      .join(' · ')
    potEl.textContent = pk.pot > 0 ? `底池 ${pk.pot}` : ''

    const res = pk.lastResult
    const winners = new Set(res?.winners ?? [])
    const deltaOf = (seat: number) => {
      if (!res?.deltas) return 0
      const i = pk.seats.findIndex((s) => s.seat === seat)
      return i >= 0 ? (res.deltas[i] ?? 0) : 0
    }

    seatsEl.innerHTML = pk.seats
      .map((s, i) => {
        const angle = 90 + (360 / n) * i // seat 0 固定在下方
        const rad = (angle * Math.PI) / 180
        const cx = 50 + 39 * Math.cos(rad)
        const cy = 47 + 33 * Math.sin(rad)
        const bx = 50 + 17 * Math.cos(rad)
        const by = 45 + 15 * Math.sin(rad)
        const name = this.names[s.seat] ?? `座位 ${s.seat}`
        const turn = pk.toAct != null && pk.toAct === s.seat
        const cls = ['pk-seat']
        if (turn) cls.push('pk-turn')
        if (s.folded) cls.push('pk-fold')
        if (winners.has(s.seat)) cls.push('pk-win')

        const cards = (s.cards ?? []).slice(0, 2)
        const cardHtml = cards.length
          ? cards.map((c) => cardEl(c, 'seat')).join('')
          : s.folded
            ? ''
            : backEl() + backEl()
        const isButton = pk.button === s.seat

        const delta = deltaOf(s.seat)
        // 盈亏和筹码放同一行，牌板高度固定，顶部座位才不会被顶出桌面
        const deltaHtml =
          winners.has(s.seat) && delta > 0
            ? `<span class="pk-stack" style="color:#7ee2a8">+${delta}</span>`
            : ''
        const plate = `<div class="pk-plate">
              <span class="pk-name">${esc(name)}</span>
              <span class="pk-line">
                <span class="pk-stack"${s.allin && !s.folded ? ' style="color:#f4a63c"' : ''}>${
                  s.folded ? '弃牌' : s.allin ? `全下 ${s.stack}` : s.stack
                }</span>
                ${deltaHtml}
              </span>
            </div>`
        const cardsBlock = cardHtml ? `<div class="pk-cards">${cardHtml}</div>` : ''
        // 上半桌（cy 在中心以上）牌放牌板下面，避免顶出桌面
        const upper = Math.sin(rad) < 0
        return `
          <div class="${cls.join(' ')}" style="left:${cx}%;top:${cy}%">
            ${upper ? plate + cardsBlock : cardsBlock + plate}
            ${isButton ? '<div class="pk-btn" style="right:-2.2cqw;top:0;bottom:auto;transform:translate(50%,-30%)">D</div>' : ''}
          </div>
          ${s.bet > 0 ? `<div class="pk-bet" style="left:${bx}%;top:${by}%">${s.bet}</div>` : ''}`
      })
      .join('')

    // 每手结算提示（收池者/牌型/金额），挂在牌桌中心，不跟座位抢位置
    const resultEl = root.querySelector('.pk-result') as HTMLElement | null
    if (resultEl) {
      const settledWinners = res?.winners ?? []
      // 池子已清空才代表这一手真结算了；否则是新一手进行中，别摆上一手的结果
      if (res && settledWinners.length > 0 && (pk.pot ?? 0) === 0) {
        const who = settledWinners.map((w) => this.names[w] ?? `座位 ${w}`).join(' / ')
        const label = res.label ? `（${res.label}）` : ''
        const gain = Math.max(...(res.deltas ?? [0]))
        resultEl.textContent = `${who} 赢 ${gain}${label}`
      } else {
        resultEl.textContent = ''
      }
    }
  }
}

// ---- 帧归一 ---------------------------------------------------------------

interface PokerSeatRaw {
  seat: number
  stack?: number
  bet?: number
  total?: number
  folded?: boolean
  allin?: boolean
  cards?: string[]
  score?: number
}

interface PokerVisible {
  board?: string[]
  pot?: number
  street?: number
  street_name?: string
  hand_no?: number
  button?: number
  to_act?: number | null
  players?: PokerSeatRaw[]
  last_result?: {
    label?: string
    winners?: number[]
    deltas?: number[]
    board?: string[]
  } | null
}

function baseFrame(v: PokerVisible | undefined, size: number): ViewFrame {
  const seats = (v?.players ?? []).map((p, i) => ({
    seat: typeof p.seat === 'number' ? p.seat : i,
    stack: Number(p.stack ?? p.score ?? 0),
    bet: Number(p.bet ?? 0),
    folded: Boolean(p.folded),
    allin: Boolean(p.allin),
    cards: p.cards ?? [],
  }))
  const poker: PokerFrame = {
    board: v?.board ?? [],
    pot: Number(v?.pot ?? 0),
    street: Number(v?.street ?? 0),
    streetName: v?.street_name ?? '',
    handNo: Number(v?.hand_no ?? NaN),
    button: typeof v?.button === 'number' ? v.button : -1,
    toAct: typeof v?.to_act === 'number' ? v.to_act : null,
    seats,
    lastResult: v?.last_result ?? null,
  }
  return { size, players: [], food: [], extra: { poker } }
}

// fallback: 新游戏请写沙盘 adapt（arena.sandbox@1 顶层导出 live/replay）；board.frameFrom* 仅作降级，不再新增游戏分支。
function frameFromLiveState(frame: LiveStateFrame, size: number): ViewFrame {
  const f = baseFrame(frame as unknown as PokerVisible, size)
  // 自己坐的座位：服务端把底牌放在帧顶层的 private
  const priv = (frame as unknown as { private?: { seat?: number; hole?: string[] } }).private
  const pk = f.extra?.poker as PokerFrame | undefined
  if (pk && priv?.hole?.length) {
    const seat = Number(priv.seat ?? frame.you ?? 0)
    const s = pk.seats.find((x) => x.seat === seat)
    if (s && s.cards.length === 0) s.cards = priv.hole
  }
  return f
}

function frameFromReplayTurn(turn: ReplayTurn, size: number): ViewFrame {
  // 回放里每个座位都有自己视角的 obs（含 private 底牌），拼起来就是「上帝视角」
  const holes: Record<number, string[]> = {}
  let visible: PokerVisible | undefined
  for (const o of turn.obs ?? []) {
    const v = o.visible as PokerVisible | undefined
    if (!visible && v?.players?.length) visible = v
    const p = (o as unknown as { private?: { hole?: string[] } }).private
    if (p?.hole?.length) holes[o.seat] = p.hole
  }
  const f = baseFrame(visible, size)
  const pk = f.extra?.poker as PokerFrame | undefined
  if (pk) {
    for (const s of pk.seats) {
      if (s.cards.length === 0 && holes[s.seat]) s.cards = holes[s.seat]
    }
  }
  return f
}

export const pokerBoard: BoardType = {
  board: 'poker',
  createRenderer: () => new PokerRenderer(),
  frameFromLiveState,
  frameFromReplayTurn,
  actionLabel: (a) => POKER_ACTION_LABEL[a] ?? a,
  labels: { score: '筹码' },
}
