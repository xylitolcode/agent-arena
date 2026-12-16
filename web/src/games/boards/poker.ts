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

// 牌桌铺满宿主：容器宽高由平台页给，内部一律用 cqmin（容器短边 1%），
// 宽屏不会被拉扁，窄栏也不会溢出裁剪。
const CSS = `
.pk-root{position:relative;width:100%;height:100%;container-type:size;overflow:hidden;
  --ring-w:min(96cqw,142cqh);--ring-h:min(94cqh,70cqw);--rail:clamp(7px,3.1cqmin,20px);
  border-radius:1.4cqmin;
  font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:#eef5f0;user-select:none;
  background:
    radial-gradient(70% 55% at 50% 8%,rgba(130,165,190,.12),transparent 72%),
    radial-gradient(85% 75% at 50% 112%,rgba(0,0,0,.6),transparent 62%),
    linear-gradient(180deg,#0a1319,#070d11 60%,#050a0d)}
/* 桌沿：实木包边 + 金属高光 */
.pk-rail{position:absolute;left:50%;top:50%;
  width:calc(var(--ring-w) + var(--rail)*2);height:calc(var(--ring-h) + var(--rail)*2);
  transform:translate(-50%,-50%);border-radius:50%/46%;
  background:
    linear-gradient(155deg,#7d502c 0%,#301b0f 20%,#5d3720 43%,#1b100a 66%,#6d4326 86%,#2a180e 100%);
  box-shadow:
    0 0 0 1px rgba(216,180,90,.38),
    inset 0 0 0 1px rgba(255,255,255,.1),
    inset 0 7px 16px rgba(255,200,130,.1),
    inset 0 -16px 28px rgba(0,0,0,.6),
    0 32px 66px rgba(0,0,0,.62)}
/* 毡面：绒布纹理 + 顶光 + 金色内圈 */
.pk-felt{position:absolute;left:50%;top:50%;width:var(--ring-w);height:var(--ring-h);
  transform:translate(-50%,-50%);border-radius:50%/46%;overflow:hidden;
  background:
    radial-gradient(ellipse at 50% 24%,rgba(255,255,255,.13),transparent 46%),
    radial-gradient(ellipse at 50% 46%,var(--felt1) 0%,var(--felt2) 44%,var(--felt3) 100%);
  box-shadow:
    0 0 0 2px rgba(216,180,90,.3),
    inset 0 0 0 1px rgba(255,255,255,.07),
    inset 0 0 68px rgba(0,0,0,.6),
    inset 0 -26px 60px rgba(0,0,0,.45),
    0 16px 38px rgba(0,0,0,.45)}
.pk-felt::before{content:"";position:absolute;inset:0;pointer-events:none;
  background-image:
    repeating-linear-gradient(48deg,rgba(255,255,255,.022) 0 1px,transparent 1px 3px),
    repeating-linear-gradient(-48deg,rgba(0,0,0,.04) 0 1px,transparent 1px 3px)}
.pk-felt::after{content:"";position:absolute;inset:6%;border-radius:50%/46%;pointer-events:none;
  border:1px solid rgba(216,180,90,.2);
  box-shadow:inset 0 0 0 1px rgba(255,255,255,.03),inset 0 0 40px rgba(0,0,0,.3)}
.pk-emblem{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);white-space:nowrap;
  font-size:clamp(8px,2.5cqmin,16px);font-weight:800;letter-spacing:.34em;pointer-events:none;
  color:rgba(216,180,90,.1)}
/* 座位环与毡面同框同尺寸：座位/下注的百分比坐标都相对这块 */
.pk-seats{position:absolute;left:50%;top:50%;width:var(--ring-w);height:var(--ring-h);
  transform:translate(-50%,-50%)}
.pk-center{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);
  display:flex;flex-direction:column;align-items:center;gap:2.4cqmin;width:74%}
.pk-boardrow{display:flex;gap:1.1cqmin;justify-content:center;align-items:flex-end;
  filter:drop-shadow(0 7px 14px rgba(0,0,0,.5))}
.pk-boardrow .pk-card{transform-origin:50% 130%}
.pk-boardrow .pk-card:nth-child(1){transform:rotate(-3.2deg) translateY(1px)}
.pk-boardrow .pk-card:nth-child(2){transform:rotate(-1.6deg)}
.pk-boardrow .pk-card:nth-child(4){transform:rotate(1.6deg)}
.pk-boardrow .pk-card:nth-child(5){transform:rotate(3.2deg) translateY(1px)}
.pk-meta{display:flex;align-items:center;gap:1.4cqmin;font-size:clamp(9px,2.2cqmin,13px)}
.pk-street{color:#bdd8c9;letter-spacing:.12em;font-weight:600;opacity:.88}
.pk-street:empty{display:none}
.pk-pot{display:inline-flex;align-items:center;gap:.8cqmin;padding:.5cqmin 1.5cqmin;
  border-radius:99px;font-weight:700;letter-spacing:.04em;color:var(--cream);
  background:linear-gradient(180deg,rgba(216,180,90,.18),rgba(216,180,90,.05));
  border:1px solid rgba(216,180,90,.38);
  box-shadow:0 0 18px rgba(216,180,90,.16),inset 0 1px 0 rgba(255,255,255,.08);
  text-shadow:0 0 10px rgba(216,180,90,.5)}
.pk-pot:empty{display:none}
.pk-pot::before{content:"";width:1.5cqmin;height:1.5cqmin;border-radius:50%;
  background:radial-gradient(circle at 34% 30%,#ffe9a8,#d8b45a 55%,#8a6a22);
  box-shadow:inset 0 0 0 .22cqmin rgba(255,255,255,.45),0 0 8px rgba(216,180,90,.5)}
.pk-seat{position:absolute;transform:translate(-50%,-50%);display:flex;flex-direction:column;
  align-items:center;gap:1cqmin;transition:opacity .25s ease}
.pk-plate{display:flex;align-items:center;gap:1.1cqmin;padding:.8cqmin 1.7cqmin .8cqmin .8cqmin;
  border-radius:99px;max-width:38cqmin;white-space:nowrap;
  background:linear-gradient(180deg,rgba(10,22,17,.94),rgba(4,10,8,.95));
  border:1px solid rgba(216,180,90,.26);
  box-shadow:0 8px 20px rgba(0,0,0,.5),inset 0 1px 0 rgba(255,255,255,.07)}
.pk-av{flex:0 0 auto;width:6cqmin;height:6cqmin;border-radius:50%;display:grid;place-items:center;
  font-size:2.9cqmin;font-weight:800;color:#08130f;
  background:radial-gradient(circle at 34% 28%,hsl(var(--h) 72% 74%),hsl(var(--h) 62% 46%) 62%,hsl(var(--h) 58% 34%));
  box-shadow:0 0 0 1px rgba(255,255,255,.28),0 0 14px hsl(var(--h) 70% 55% / .35)}
.pk-pinfo{display:flex;flex-direction:column;align-items:flex-start;gap:.25cqmin;min-width:0}
.pk-name{font-size:clamp(9px,2.4cqmin,14px);font-weight:700;letter-spacing:.01em;
  max-width:25cqmin;overflow:hidden;text-overflow:ellipsis}
.pk-line{display:flex;align-items:baseline;gap:.6cqmin;line-height:1}
.pk-stack{font-size:clamp(8px,2.1cqmin,12px);color:#9fd0b8;font-weight:600;
  font-variant-numeric:tabular-nums}
.pk-seat.pk-turn .pk-plate{border-color:rgba(244,231,195,.85);
  box-shadow:0 0 0 1px rgba(244,231,195,.45),0 0 30px rgba(244,231,195,.3),0 8px 22px rgba(0,0,0,.55)}
.pk-seat.pk-fold{opacity:.36;filter:saturate(.35)}
.pk-seat.pk-win .pk-plate{border-color:rgba(126,226,168,.8);animation:pk-win 1.8s ease-in-out infinite}
@keyframes pk-win{
  0%,100%{box-shadow:0 0 0 1px rgba(126,226,168,.55),0 0 20px rgba(126,226,168,.22)}
  50%{box-shadow:0 0 0 2px rgba(126,226,168,.85),0 0 36px rgba(126,226,168,.5)}}
.pk-cards{display:flex;gap:.55cqmin;align-items:flex-end;filter:drop-shadow(0 5px 10px rgba(0,0,0,.5))}
.pk-card{position:relative;border-radius:1.1cqmin;overflow:hidden;line-height:1;color:#12171a;
  background:linear-gradient(168deg,#ffffff 0%,#f6f8f6 56%,#e2e7e4 100%);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.9),0 0 0 1px rgba(0,0,0,.24),0 4px 10px rgba(0,0,0,.55)}
.pk-card::after{content:"";position:absolute;inset:.32cqmin;border-radius:.8cqmin;
  border:1px solid rgba(0,0,0,.05);pointer-events:none}
.pk-card .pk-r{position:absolute;left:.5em;top:.36em;font-weight:800;line-height:1}
.pk-card .pk-s{position:absolute;left:.5em;top:1.62em;font-size:.94em;line-height:1;opacity:.92}
.pk-card .pk-big{position:absolute;left:50%;top:62%;transform:translate(-50%,-50%);
  font-size:1.55em;line-height:1;opacity:.9}
.pk-card.pk-seat-card .pk-big{display:none}
.pk-card.pk-red{color:#cf2135}
.pk-card.pk-board{width:8.2cqmin;height:11.5cqmin;font-size:2.5cqmin}
.pk-card.pk-seat-card{width:5.8cqmin;height:8.2cqmin;font-size:2cqmin}
.pk-card.pk-back{color:transparent;
  background:linear-gradient(150deg,#123a6b 0%,#0a2248 55%,#0e2b56 100%);
  box-shadow:inset 0 0 0 1px rgba(216,180,90,.38),0 0 0 1px rgba(0,0,0,.3),0 3px 8px rgba(0,0,0,.5)}
.pk-card.pk-back::before{content:"";position:absolute;inset:.55em .4em;border-radius:.45em;
  border:1px solid rgba(216,180,90,.34);
  background:
    repeating-linear-gradient(45deg,rgba(150,190,240,.16) 0 2px,transparent 2px 5px),
    repeating-linear-gradient(-45deg,rgba(150,190,240,.1) 0 2px,transparent 2px 5px)}
.pk-bet{position:absolute;transform:translate(-50%,-50%);display:flex;align-items:center;gap:.6cqmin;
  padding:.5cqmin 1.4cqmin .5cqmin 1.05cqmin;border-radius:99px;font-weight:700;
  font-size:clamp(8px,2cqmin,11px);color:#f6e6bd;font-variant-numeric:tabular-nums;
  background:linear-gradient(180deg,rgba(22,36,30,.96),rgba(6,14,11,.96));
  border:1px solid rgba(216,180,90,.34);
  box-shadow:0 6px 14px rgba(0,0,0,.55),inset 0 1px 0 rgba(255,255,255,.06)}
.pk-bet::before{content:"";width:1.7cqmin;height:1.7cqmin;border-radius:50%;
  background:radial-gradient(circle at 34% 30%,#ff9a7a,#cf3a4e 58%,#7d1626);
  box-shadow:inset 0 0 0 .3cqmin rgba(255,255,255,.5),0 0 0 1px rgba(0,0,0,.55)}
.pk-btn{position:absolute;transform:translate(50%,50%);width:3.9cqmin;height:3.9cqmin;border-radius:50%;
  display:flex;align-items:center;justify-content:center;color:#3c2c0d;
  font-size:clamp(7px,1.7cqmin,10px);font-weight:800;z-index:2;
  background:linear-gradient(180deg,#fffaea,#edd79c 55%,#c9a94f);
  box-shadow:0 0 0 1px rgba(255,255,255,.5),0 0 0 2px rgba(216,180,90,.55),0 4px 10px rgba(0,0,0,.6)}
.pk-tag{position:absolute;transform:translate(-50%,-50%);padding:.3cqmin 1.1cqmin;border-radius:99px;
  font-size:clamp(7px,1.8cqmin,10px);font-weight:700;white-space:nowrap;
  background:rgba(0,0,0,.5);border:1px solid rgba(255,255,255,.15)}
.pk-tag.pk-allin{color:#ffc46b;border-color:rgba(244,166,60,.6);
  background:linear-gradient(180deg,rgba(244,166,60,.3),rgba(244,166,60,.12));
  box-shadow:0 0 12px rgba(244,166,60,.25)}
.pk-result{padding:.7cqmin 2.2cqmin;border-radius:99px;font-weight:700;white-space:nowrap;
  max-width:100%;overflow:hidden;text-overflow:ellipsis;color:var(--cream);
  font-size:clamp(8px,2.1cqmin,12px);
  background:linear-gradient(180deg,rgba(12,22,17,.92),rgba(6,12,9,.95));
  border:1px solid rgba(216,180,90,.55);
  box-shadow:0 0 26px rgba(216,180,90,.22),inset 0 1px 0 rgba(255,255,255,.1);
  animation:pk-pop .32s ease-out}
@keyframes pk-pop{from{opacity:0;transform:translateY(4px) scale(.96)}}
.pk-result:empty{display:none}
.pk-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:1.6cqmin;
  font-size:clamp(9px,2.3cqmin,13px);color:#a9c9b8;letter-spacing:.1em}
.pk-wait::before{content:"";width:2cqmin;height:2cqmin;border-radius:50%;
  border:2px solid rgba(216,180,90,.25);border-top-color:rgba(244,231,195,.9);
  animation:pk-spin 1.1s linear infinite}
@keyframes pk-spin{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){.pk-seat.pk-win .pk-plate,.pk-wait::before,.pk-result{animation:none}}
`

function cardEl(code: string, size: 'board' | 'seat'): string {
  const rank = code.slice(0, -1)
  const suit = code.slice(-1) as Suit
  const label = rank === 'T' ? '10' : rank
  const red = SUIT_RED[suit] ? ' pk-red' : ''
  const glyph = SUIT_GLYPH[suit] ?? ''
  return `<div class="pk-card ${size === 'board' ? 'pk-board' : 'pk-seat-card'}${red}">
    <span class="pk-r">${label}</span><span class="pk-s">${glyph}</span><span class="pk-big">${glyph}</span></div>`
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
      <div class="pk-rail"></div>
      <div class="pk-felt"><div class="pk-emblem">TEXAS HOLD'EM</div></div>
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
        // 百分比坐标相对 .pk-seats（= 毡面同框），座位贴环边、下注靠内一圈
        const cx = 50 + 36 * Math.cos(rad)
        const cy = 50 + 36 * Math.sin(rad)
        const bx = 50 + 18 * Math.cos(rad)
        const by = 50 + 18 * Math.sin(rad)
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
              <span class="pk-av">${esc(String(name).trim().slice(0, 1) || '?')}</span>
              <span class="pk-pinfo">
                <span class="pk-name">${esc(name)}</span>
                <span class="pk-line">
                  <span class="pk-stack"${s.allin && !s.folded ? ' style="color:#f4a63c"' : ''}>${
                    s.folded ? '弃牌' : s.allin ? `全下 ${s.stack}` : s.stack
                  }</span>
                  ${deltaHtml}
                </span>
              </span>
            </div>`
        const cardsBlock = cardHtml ? `<div class="pk-cards">${cardHtml}</div>` : ''
        // 上半桌（cy 在中心以上）牌放牌板下面，避免顶出桌面
        const upper = Math.sin(rad) < 0
        const hue = (i * 67 + 28) % 360
        return `
          <div class="${cls.join(' ')}" style="left:${cx}%;top:${cy}%;--h:${hue}">
            ${upper ? plate + cardsBlock : cardsBlock + plate}
            ${isButton ? '<div class="pk-btn" style="right:-2.2cqmin;top:0;bottom:auto;transform:translate(50%,-30%)">D</div>' : ''}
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

export const pokerBoard: BoardType = {
  board: 'poker',
  createRenderer: () => new PokerRenderer(),
  actionLabel: (a) => POKER_ACTION_LABEL[a] ?? a,
  labels: { score: '筹码' },
}
