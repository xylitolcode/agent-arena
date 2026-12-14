// 沙盘：texas-holdem（board=poker 语义）。
// 契约 arena.sandbox@1。DOM/CSS 实现（牌面是文字+花色，字体排印比 canvas 清楚）。
// 渲染归游戏包自己维护；平台仅在沙盘缺失/加载失败时回落 web/src/games/boards/poker.ts。
// 只读 ViewFrame.extra.poker 的公共信息；底牌由 board 的 frameFrom* 归一后放进 seats[].cards。
export const contract = 'arena.sandbox@1'

const SUIT_GLYPH = { s: '♠', h: '♥', d: '♦', c: '♣' }
const SUIT_RED = { s: false, h: true, d: true, c: false }
const STREET_NAME = ['翻前', '翻牌', '转牌', '河牌', '摊牌']
const STREET_ALIAS = { preflop: '翻前', flop: '翻牌', turn: '转牌', river: '河牌', showdown: '摊牌' }
const POKER_ACTION_LABEL = {
  FOLD: '弃牌',
  CHECK: '过牌',
  CALL: '跟注',
  'RAISE:min': '最小加注',
  'RAISE:half': '半池加注',
  'RAISE:pot': '一池加注',
  'RAISE:allin': '全下',
  STAY: '过',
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

function streetLabel(pk) {
  const raw = (pk.streetName || '').trim().toLowerCase()
  return STREET_ALIAS[raw] || pk.streetName || STREET_NAME[pk.street] || ''
}

function cardEl(code, size) {
  const rank = code.slice(0, -1)
  const suit = code.slice(-1)
  const label = rank === 'T' ? '10' : rank
  const red = SUIT_RED[suit] ? ' pk-red' : ''
  return (
    '<div class="pk-card ' + (size === 'board' ? 'pk-board' : 'pk-seat-card') + red + '">' +
    '<span class="pk-r">' + label + '</span><span class="pk-s">' + (SUIT_GLYPH[suit] || '') + '</span></div>'
  )
}
function backEl() {
  return '<div class="pk-card pk-back pk-seat-card"></div>'
}
function parseHex(hex, fallback) {
  const m = /^#?([0-9a-fA-F]{6})$/.exec((hex || '').trim())
  if (!m) return fallback
  const v = parseInt(m[1], 16)
  return { r: (v >> 16) & 255, g: (v >> 8) & 255, b: v & 255 }
}
function mix(c, target, t) {
  const f = (k) => Math.round(c[k] + (target[k] - c[k]) * t)
  return 'rgb(' + f('r') + ',' + f('g') + ',' + f('b') + ')'
}
function feltVars(boardHex, primaryHex) {
  const base = parseHex(boardHex, { r: 18, g: 58, b: 44 })
  const gold = parseHex(primaryHex, { r: 216, g: 180, b: 90 })
  const white = { r: 255, g: 255, b: 255 }
  const black = { r: 0, g: 0, b: 0 }
  return {
    '--felt1': mix(base, white, 0.16),
    '--felt2': 'rgb(' + base.r + ',' + base.g + ',' + base.b + ')',
    '--felt3': mix(base, black, 0.55),
    '--gold-soft': 'rgba(' + gold.r + ',' + gold.g + ',' + gold.b + ',.32)',
    '--cream': mix(gold, white, 0.72),
  }
}
function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
}

export function create() {
  let stage = null
  let ready = false
  let names = {}
  let last = null

  function draw(frame) {
    const root = stage
    if (!root) return
    const wait = root.querySelector('.pk-wait')
    const pk = frame && frame.extra ? frame.extra.poker : undefined
    if (!pk) {
      if (wait) wait.style.display = 'flex'
      return
    }
    if (wait) wait.style.display = 'none'

    const n = Math.max(1, pk.seats.length)
    const boardRow = root.querySelector('.pk-boardrow')
    const streetEl = root.querySelector('.pk-street')
    const potEl = root.querySelector('.pk-pot')
    const seatsEl = root.querySelector('.pk-seats')

    const board = pk.board || []
    boardRow.innerHTML = board.slice(0, 5).map((c) => cardEl(c, 'board')).join('')
    const streetName = streetLabel(pk)
    streetEl.textContent = [
      Number.isFinite(pk.handNo) ? '第 ' + (pk.handNo + 1) + ' 手' : '',
      streetName,
    ]
      .filter(Boolean)
      .join(' · ')
    potEl.textContent = pk.pot > 0 ? '底池 ' + pk.pot : ''

    const res = pk.lastResult
    const winners = new Set((res && res.winners) || [])
    const deltaOf = (seat) => {
      if (!res || !res.deltas) return 0
      const i = pk.seats.findIndex((s) => s.seat === seat)
      return i >= 0 ? res.deltas[i] || 0 : 0
    }

    seatsEl.innerHTML = pk.seats
      .map((s, i) => {
        const angle = 90 + (360 / n) * i
        const rad = (angle * Math.PI) / 180
        const cx = 50 + 39 * Math.cos(rad)
        const cy = 47 + 33 * Math.sin(rad)
        const bx = 50 + 17 * Math.cos(rad)
        const by = 45 + 15 * Math.sin(rad)
        const name = names[s.seat] != null ? names[s.seat] : '座位 ' + s.seat
        const turn = pk.toAct != null && pk.toAct === s.seat
        const cls = ['pk-seat']
        if (turn) cls.push('pk-turn')
        if (s.folded) cls.push('pk-fold')
        if (winners.has(s.seat)) cls.push('pk-win')

        const cards = (s.cards || []).slice(0, 2)
        const cardHtml = cards.length
          ? cards.map((c) => cardEl(c, 'seat')).join('')
          : s.folded
            ? ''
            : backEl() + backEl()
        const isButton = pk.button === s.seat
        const delta = deltaOf(s.seat)
        const deltaHtml =
          winners.has(s.seat) && delta > 0 ? '<span class="pk-stack" style="color:#7ee2a8">+' + delta + '</span>' : ''
        const plate =
          '<div class="pk-plate">' +
          '<span class="pk-name">' + esc(name) + '</span>' +
          '<span class="pk-line">' +
          '<span class="pk-stack"' + (s.allin && !s.folded ? ' style="color:#f4a63c"' : '') + '>' +
          (s.folded ? '弃牌' : s.allin ? '全下 ' + s.stack : s.stack) +
          '</span>' +
          deltaHtml +
          '</span></div>'
        const cardsBlock = cardHtml ? '<div class="pk-cards">' + cardHtml + '</div>' : ''
        const upper = Math.sin(rad) < 0
        return (
          '<div class="' + cls.join(' ') + '" style="left:' + cx + '%;top:' + cy + '%">' +
          (upper ? plate + cardsBlock : cardsBlock + plate) +
          (isButton
            ? '<div class="pk-btn" style="right:-2.2cqw;top:0;bottom:auto;transform:translate(50%,-30%)">D</div>'
            : '') +
          '</div>' +
          (s.bet > 0 ? '<div class="pk-bet" style="left:' + bx + '%;top:' + by + '%">' + s.bet + '</div>' : '')
        )
      })
      .join('')

    const resultEl = root.querySelector('.pk-result')
    if (resultEl) {
      const settledWinners = (res && res.winners) || []
      if (res && settledWinners.length > 0 && (pk.pot || 0) === 0) {
        const who = settledWinners.map((w) => (names[w] != null ? names[w] : '座位 ' + w)).join(' / ')
        const label = res.label ? '（' + res.label + '）' : ''
        const gain = Math.max.apply(null, (res.deltas || [0]))
        resultEl.textContent = who + ' 赢 ' + gain + label
      } else {
        resultEl.textContent = ''
      }
    }
  }

  return {
    mount(host, ctx) {
      const opts = ctx || {}
      names = opts.seatNames || {}
      host.innerHTML = ''
      const style = document.createElement('style')
      style.textContent = CSS
      const root = document.createElement('div')
      root.className = 'pk-root'
      root.setAttribute('data-sandbox', 'poker')
      const vars = feltVars(opts.style && opts.style.board, opts.style && opts.style.primary)
      for (const k of Object.keys(vars)) root.style.setProperty(k, vars[k])
      root.innerHTML =
        '<div class="pk-felt"></div>' +
        '<div class="pk-center">' +
        '<div class="pk-boardrow"></div>' +
        '<div class="pk-meta"><span class="pk-street"></span><span class="pk-pot"></span></div>' +
        '<div class="pk-result"></div>' +
        '</div>' +
        '<div class="pk-seats"></div>' +
        '<div class="pk-wait">等待牌局开始…</div>'
      host.appendChild(style)
      host.appendChild(root)
      stage = root
      ready = true
      if (last) draw(last)
    },
    update(frame) {
      last = frame
      if (ready) draw(frame)
    },
    seek(tick, frame) {
      if (frame) {
        last = frame
        if (ready) draw(frame)
      }
    },
    destroy() {
      ready = false
      stage = null
    },
    labels: {
      score: '筹码',
      action: (a) => POKER_ACTION_LABEL[a] || a,
      event: () => null,
    },
  }
}

// ---- adapt：raw 帧 → ViewFrame（原 board=poker 的 frameFrom* 逻辑，逐字搬来）----
function basePokerFrame(v, size) {
  const src = v || {}
  const seats = (src.players || []).map((p, i) => ({
    seat: typeof p.seat === 'number' ? p.seat : i,
    stack: Number(p.stack != null ? p.stack : p.score != null ? p.score : 0),
    bet: Number(p.bet != null ? p.bet : 0),
    folded: Boolean(p.folded),
    allin: Boolean(p.allin),
    cards: p.cards || [],
  }))
  const poker = {
    board: src.board || [],
    pot: Number(src.pot != null ? src.pot : 0),
    street: Number(src.street != null ? src.street : 0),
    streetName: src.street_name || '',
    handNo: Number(src.hand_no != null ? src.hand_no : NaN),
    button: typeof src.button === 'number' ? src.button : -1,
    toAct: typeof src.to_act === 'number' ? src.to_act : null,
    seats,
    lastResult: src.last_result || null,
  }
  return { size, players: [], food: [], extra: { poker } }
}
export const adapt = {
  live(raw, ctx) {
    const f = basePokerFrame(raw, ctx.size)
    const priv = raw && raw.private
    const pk = f.extra.poker
    if (pk && priv && priv.hole && priv.hole.length) {
      const seat = Number(priv.seat != null ? priv.seat : raw.you != null ? raw.you : 0)
      const s = pk.seats.find((x) => x.seat === seat)
      if (s && s.cards.length === 0) s.cards = priv.hole
    }
    return f
  },
  replay(rawTurn, ctx) {
    const holes = {}
    let visible
    for (const o of rawTurn.obs || []) {
      const v = o.visible
      if (!visible && v && v.players && v.players.length) visible = v
      const p = o.private
      if (p && p.hole && p.hole.length) holes[o.seat] = p.hole
    }
    const f = basePokerFrame(visible, ctx.size)
    const pk = f.extra.poker
    for (const s of pk.seats) {
      if (s.cards.length === 0 && holes[s.seat]) s.cards = holes[s.seat]
    }
    return f
  },
}
