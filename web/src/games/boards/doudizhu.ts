import type { LiveStateFrame } from '@/lib/api/types'
import type { ReplayTurn } from '@/types'
import type { BoardRenderer, BoardRenderOptions, BoardType, ViewFrame } from '../types'
import type { DdzFrame } from './frames'

// 动作码 → 中文（斗地主招式文案属于渲染层，别写进平台页）
// 【fallback 渲染器】仅在游戏未声明 sandbox 或沙盘加载失败时由平台回落使用；
// 新增游戏应自带 games/<slug>/sandbox/，不要再往这里加游戏专属逻辑。
const DDZ_ACTION_LABEL: Record<string, string> = {
  'BID:0': '不叫',
  'BID:1': '叫 1 分',
  'BID:2': '叫 2 分',
  'BID:3': '叫 3 分',
  PASS: '不出',
  STAY: '过',
}

function ddzActionLabel(a: string): string {
  if (a.startsWith('PLAY:')) return `出 ${a.slice(5)}`
  return DDZ_ACTION_LABEL[a] ?? a
}

/**
 * 斗地主牌桌渲染器（board=doudizhu）。DOM 实现，理由同 poker：牌面是文字，
 * 用字体排印比在 canvas 里画字清楚。
 *
 * 只依赖 ViewFrame.extra.ddz 里的公共信息（各家手牌张数、桌上一手、倍数、叫分）；
 * 自家手牌来自帧顶层 private.hand，回放里每个座位都有自己的 private，拼起来即上帝视角。
 */

const RANK_LABEL: Record<string, string> = { T: '10', x: '小', X: '大' }
const KIND_LABEL: Record<string, string> = {
  single: '单',
  pair: '对',
  trips: '三张',
  trips1: '三带一',
  trips2: '三带二',
  straight: '顺子',
  pairs: '连对',
  plane: '飞机',
  plane1: '飞机带单',
  plane2: '飞机带对',
  four2: '四带二',
  four22: '四带两对',
  bomb: '炸弹',
  rocket: '王炸',
}

const CSS = `
.dz-root{position:relative;width:660px;max-width:100%;aspect-ratio:16/10;container-type:inline-size;
  font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:#f3ece0;user-select:none}
.dz-felt{position:absolute;inset:3%;border-radius:2.6cqw;
  background:radial-gradient(ellipse at 50% 42%,var(--t1) 0%,var(--t2) 58%,var(--t3) 100%);
  box-shadow:inset 0 0 0 2px var(--gold-soft),inset 0 0 50px rgba(0,0,0,.5),0 10px 26px rgba(0,0,0,.45)}
.dz-seat{position:absolute;transform:translate(-50%,-50%);display:flex;flex-direction:column;
  align-items:center;gap:.7cqw;min-width:17cqw;max-width:30cqw}
.dz-plate{display:flex;flex-direction:column;align-items:center;gap:.25cqw;padding:.75cqw 1.4cqw;
  border-radius:1.2cqw;background:rgba(24,10,8,.74);border:1px solid var(--gold-soft);white-space:nowrap}
.dz-name{font-size:clamp(9px,2.3cqw,13px);font-weight:600;max-width:26cqw;overflow:hidden;text-overflow:ellipsis}
.dz-sub{font-size:clamp(8px,2cqw,11px);color:#e2c9a6;font-variant-numeric:tabular-nums}
.dz-roleline{display:flex;align-items:center;gap:.6cqw}
.dz-role{padding:.15cqw .8cqw;border-radius:99px;font-size:clamp(6px,1.6cqw,9px);font-weight:700;letter-spacing:.05em}
.dz-role.dz-landlord{background:rgba(240,182,74,.22);color:#ffd58a;border:1px solid rgba(240,182,74,.6)}
.dz-role.dz-farmer{background:rgba(140,200,255,.14);color:#a9d4ff;border:1px solid rgba(140,200,255,.45)}
.dz-seat.dz-turn .dz-plate{border-color:#ffe2b0;box-shadow:0 0 0 1px rgba(255,226,176,.5),0 0 16px rgba(255,190,120,.35)}
.dz-seat.dz-win .dz-plate{border-color:#7ee2a8;box-shadow:0 0 16px rgba(126,226,168,.45)}
.dz-center{position:absolute;left:50%;top:42%;transform:translate(-50%,-50%);
  display:flex;flex-direction:column;align-items:center;gap:1.4cqw;width:80%}
.dz-meta{display:flex;align-items:center;gap:1.4cqw;font-size:clamp(9px,2.2cqw,12px);color:#f0dcbe}
.dz-meta b{color:#ffd58a;font-weight:700}
.dz-play{display:flex;gap:.5cqw;flex-wrap:wrap;justify-content:center;align-items:center;min-height:7.8cqw}
.dz-empty{font-size:clamp(8px,2cqw,11px);color:#b08e6c}
.dz-tag{padding:.3cqw 1.1cqw;border-radius:99px;background:rgba(24,10,8,.6);
  border:1px solid var(--gold-soft);font-size:clamp(8px,2cqw,11px);color:#ffe2b0;white-space:nowrap}
.dz-card{width:5.4cqw;height:7.6cqw;border-radius:.8cqw;
  background:linear-gradient(180deg,#fffdf8,#efe6d6);box-shadow:0 1px 3px rgba(0,0,0,.45);
  display:flex;align-items:center;justify-content:center;line-height:1;color:#1b1410;
  font-weight:700;font-size:2.5cqw;flex:0 0 auto}
.dz-card.dz-red{color:#c0283c}
.dz-mini{display:flex;gap:.4cqw;flex-wrap:wrap;justify-content:center}
.dz-mini .dz-card{width:3.1cqw;height:4.4cqw;font-size:1.65cqw}
.dz-hand{position:absolute;left:50%;bottom:1.5%;transform:translateX(-50%);
  display:flex;justify-content:center;align-items:flex-end;max-width:94%}
.dz-hand .dz-card{width:4.5cqw;height:6.4cqw;font-size:2.1cqw;margin-left:-1.15cqw}
.dz-hand .dz-card:first-child{margin-left:0}
.dz-mine{position:absolute;left:50%;bottom:12.5%;transform:translateX(-50%);
  display:flex;align-items:center;gap:.7cqw}
.dz-bottom{position:absolute;right:4.5%;top:5%;display:flex;gap:.5cqw;align-items:center;
  font-size:clamp(7px,1.8cqw,10px);color:#e6cba6}
.dz-bottom .dz-card{width:3.1cqw;height:4.4cqw;font-size:1.65cqw}
.dz-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
  font-size:clamp(9px,2.3cqw,13px);color:#c2a689}
`

function parseHex(hex: string | undefined, fallback: [number, number, number]): [number, number, number] {
  const m = /^#?([0-9a-fA-F]{6})$/.exec((hex ?? '').trim())
  if (!m) return fallback
  const v = parseInt(m[1], 16)
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255]
}

function mix(c: [number, number, number], t: [number, number, number], f: number): string {
  const g = (i: 0 | 1 | 2) => Math.round(c[i] + (t[i] - c[i]) * f)
  return `rgb(${g(0)},${g(1)},${g(2)})`
}

function tableVars(boardHex?: string, primaryHex?: string): Record<string, string> {
  const base = parseHex(boardHex, [42, 18, 14])
  const gold = parseHex(primaryHex, [240, 182, 74])
  return {
    '--t1': mix(base, [255, 255, 255], 0.14),
    '--t2': `rgb(${base[0]},${base[1]},${base[2]})`,
    '--t3': mix(base, [0, 0, 0], 0.55),
    '--gold-soft': `rgba(${gold[0]},${gold[1]},${gold[2]},.34)`,
  }
}

function esc(s: string): string {
  return s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string)
}

function cardEl(rank: string, extra = ''): string {
  const red = rank === 'X' ? ' dz-red' : ''
  return `<div class="dz-card${red}${extra}">${esc(RANK_LABEL[rank] ?? rank)}</div>`
}

class DdzRenderer implements BoardRenderer {
  private stage?: HTMLElement
  private ready = false
  private names: Record<number, string> = {}
  private lastFrame?: ViewFrame

  mount(container: HTMLElement, opts: BoardRenderOptions): void {
    this.names = opts.seatNames ?? {}
    container.innerHTML = ''
    const style = document.createElement('style')
    style.textContent = CSS
    const root = document.createElement('div')
    root.className = 'dz-root'
    for (const [k, v] of Object.entries(tableVars(opts.style.board, opts.style.primary))) {
      root.style.setProperty(k, v)
    }
    root.innerHTML = `
      <div class="dz-felt"></div>
      <div class="dz-bottom"></div>
      <div class="dz-center">
        <div class="dz-meta"></div>
        <div class="dz-play"></div>
        <div class="dz-tag" style="display:none"></div>
      </div>
      <div class="dz-seats"></div>
      <div class="dz-mine"></div>
      <div class="dz-hand"></div>
      <div class="dz-wait">等待发牌…</div>`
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
    this.ready = false
    this.stage = undefined
  }

  private draw(frame: ViewFrame): void {
    const root = this.stage
    const dz = frame.extra?.ddz as DdzFrame | undefined
    if (!root) return
    const wait = root.querySelector('.dz-wait') as HTMLElement | null
    if (!dz) {
      if (wait) wait.style.display = 'flex'
      return
    }
    if (wait) wait.style.display = 'none'

    const you = dz.you
    const others = dz.seats.filter((s) => s.seat !== you)
    const seatsEl = root.querySelector('.dz-seats') as HTMLElement
    const winnerSet = new Set(dz.lastResult?.winners ?? [])
    const spots = [
      { left: 18, top: 33 },
      { left: 82, top: 33 },
    ]
    seatsEl.innerHTML = others
      .map((s, i) => {
        const pos = spots[i] ?? spots[0]
        const name = this.names[s.seat] ?? `座位 ${s.seat}`
        const cls = ['dz-seat']
        if (dz.toAct != null && dz.toAct === s.seat) cls.push('dz-turn')
        if (winnerSet.has(s.seat)) cls.push('dz-win')
        const hand = dz.hands?.[s.seat] ?? []
        const roleHtml = s.role
          ? `<div class="dz-roleline"><span class="dz-role dz-${s.role}">${
              s.role === 'landlord' ? '地主' : '农民'
            }</span></div>`
          : ''
        return `<div class="${cls.join(' ')}" style="left:${pos.left}%;top:${pos.top}%">
            <div class="dz-plate">
              ${roleHtml}
              <span class="dz-name">${esc(name)}</span>
              <span class="dz-sub">${s.cardsLeft} 张 · ${s.score >= 0 ? '+' : ''}${s.score} 分</span>
            </div>
            ${
              hand.length
                ? `<div class="dz-mini">${hand.map((c) => cardEl(c)).join('')}</div>`
                : `<span class="dz-sub">出过 ${s.played} 手</span>`
            }
          </div>`
      })
      .join('')

    const centerPlay = root.querySelector('.dz-play') as HTMLElement
    const lp = dz.lastPlay
    centerPlay.innerHTML = lp?.cards?.length
      ? lp.cards.map((c) => cardEl(c)).join('')
      : `<span class="dz-empty">${dz.phase === 'bid' ? '叫分中' : '虚位以待'}</span>`

    const metaEl = root.querySelector('.dz-meta') as HTMLElement
    const bits: string[] = []
    if (Number.isFinite(dz.handNo)) bits.push(`第 ${dz.handNo + 1} 局`)
    if (dz.phase === 'bid') bits.push(`叫分 <b>${dz.bid}</b>`)
    if (dz.phase === 'play' || dz.phase === 'over') {
      bits.push(`底分 <b>${dz.base}</b>`, `倍率 <b>×${dz.mult}</b>`)
    }
    metaEl.innerHTML = bits.join(' · ')

    const tagEl = root.querySelector('.dz-tag') as HTMLElement
    const kind = lp ? KIND_LABEL[lp.type] ?? '' : ''
    if (lp && kind) {
      tagEl.style.display = 'inline-block'
      tagEl.textContent = `${this.names[lp.seat] ?? `座位 ${lp.seat}`} · ${kind}`
    } else {
      tagEl.style.display = 'none'
    }

    const bottomEl = root.querySelector('.dz-bottom') as HTMLElement
    bottomEl.innerHTML = dz.bottom?.length
      ? `<span>底牌</span>${dz.bottom.map((c) => cardEl(c)).join('')}`
      : ''

    const hand = dz.hands?.[you] ?? []
    const handEl = root.querySelector('.dz-hand') as HTMLElement
    handEl.innerHTML = hand.length
      ? hand.map((c) => cardEl(c)).join('')
      : `<span class="dz-empty">${dz.phase === 'over' ? '本局结束' : ''}</span>`

    const mineEl = root.querySelector('.dz-mine') as HTMLElement
    const me = dz.seats.find((s) => s.seat === you)
    mineEl.innerHTML = me
      ? `${me.role ? `<span class="dz-role dz-${me.role}">${
          me.role === 'landlord' ? '地主' : '农民'
        }</span>` : ''}<span class="dz-sub">${me.cardsLeft} 张 · ${
          me.score >= 0 ? '+' : ''
        }${me.score} 分</span>`
      : ''
  }
}

// ---- 帧归一 ---------------------------------------------------------------

interface DdzSeatRaw {
  seat?: number
  role?: string
  cards_left?: number
  played?: number
  score?: number
}

interface DdzVisible {
  phase?: string
  hand_no?: number
  landlord?: number
  base?: number
  mult?: number
  bid?: number
  to_act?: number | null
  bottom?: string[]
  players?: DdzSeatRaw[]
  last_play?: { seat?: number; cards?: string[]; type?: string } | null
  last_result?: { winners?: number[]; label?: string; deltas?: number[]; mult?: number } | null
}

function build(
  v: DdzVisible | undefined,
  hands: Record<number, string[]>,
  you: number,
  size: number,
): ViewFrame {
  const seats = (v?.players ?? []).map((p, i) => ({
    seat: typeof p.seat === 'number' ? p.seat : i,
    role: p.role ?? '',
    cardsLeft: Number(p.cards_left ?? 0),
    played: Number(p.played ?? 0),
    score: Number(p.score ?? 0),
  }))
  const ddz: DdzFrame = {
    phase: v?.phase ?? '',
    handNo: Number(v?.hand_no ?? NaN),
    landlord: typeof v?.landlord === 'number' ? v.landlord : -1,
    base: Number(v?.base ?? 0),
    mult: Number(v?.mult ?? 1),
    bid: Number(v?.bid ?? 0),
    toAct: typeof v?.to_act === 'number' ? v.to_act : null,
    bottom: v?.bottom ?? [],
    seats,
    lastPlay: v?.last_play
      ? {
          seat: Number(v.last_play.seat ?? -1),
          cards: v.last_play.cards ?? [],
          type: v.last_play.type ?? '',
        }
      : null,
    lastResult: v?.last_result ?? null,
    hands,
    you,
  }
  return { size, players: [], food: [], extra: { ddz } }
}

// fallback: 新游戏请写沙盘 adapt（arena.sandbox@1 顶层导出 live/replay）；board.frameFrom* 仅作降级，不再新增游戏分支。
function frameFromLiveState(frame: LiveStateFrame, size: number): ViewFrame {
  const priv = (frame as unknown as { private?: { seat?: number; hand?: string[] } }).private
  const you = Number(priv?.seat ?? frame.you ?? 0)
  const hands: Record<number, string[]> = {}
  if (priv?.hand?.length) hands[you] = priv.hand
  return build(frame as unknown as DdzVisible, hands, you, size)
}

function frameFromReplayTurn(turn: ReplayTurn, size: number): ViewFrame {
  // 回放里每个座位都有一份自己视角的 obs：visible 相同、private 各不相同，
  // 合起来就是上帝视角（三家手牌都能看）。
  const hands: Record<number, string[]> = {}
  let visible: DdzVisible | undefined
  let you = 0
  for (const o of turn.obs ?? []) {
    const p = (o as unknown as { private?: { seat?: number; hand?: string[] } }).private
    if (p?.seat != null) you = Number(p.seat)
    if (p?.hand?.length) hands[Number(p.seat ?? o.seat)] = p.hand
    const v = o.visible as DdzVisible | undefined
    if (!visible && v?.players?.length) visible = v
  }
  return build(visible, hands, you, size)
}

export const doudizhuBoard: BoardType = {
  board: 'doudizhu',
  createRenderer: () => new DdzRenderer(),
  frameFromLiveState,
  frameFromReplayTurn,
  actionLabel: ddzActionLabel,
}
