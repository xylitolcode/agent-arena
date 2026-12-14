// 梭哈（五张）沙盘：arena.sandbox@1
// 契约：export const contract / export function create() / export const adapt = { live, replay }
// 这里只负责「怎么画」和「raw 帧怎么翻成 ViewFrame」，不含任何对局规则。
export const contract = 'arena.sandbox@1'

const ACTION_LABEL = {
  FOLD: '弃牌',
  CHECK: '过牌',
  CALL: '跟注',
  'RAISE:min': '最小加注',
  'RAISE:half': '半池加注',
  'RAISE:pot': '一池加注',
  'RAISE:allin': '梭哈',
  STAY: '等待',
}
const STREET_LABEL = {
  third: '第三街',
  fourth: '第四街',
  fifth: '第五街',
  sixth: '第六街',
  showdown: '摊牌',
}
const RANK_CHAR = { T: '10' }
const SUIT_CHAR = { s: '♠', h: '♥', d: '♦', c: '♣' }
const RED_SUITS = { h: true, d: true }

const CSS = `
.sh-root{position:relative;width:100%;height:100%;min-height:420px;container-type:size;
  background:radial-gradient(ellipse at 50% 45%,var(--sh-felt,#2a1c14) 0%,#150e09 78%);
  border-radius:18px;overflow:hidden;font-family:system-ui,-apple-system,"PingFang SC",sans-serif}
.sh-center{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);text-align:center;min-width:36%}
.sh-meta{color:#d6c3b0;font-size:clamp(11px,1.5cqw,15px);letter-spacing:.02em;margin-bottom:6px}
.sh-pot{display:inline-block;margin-left:10px;padding:2px 10px;border-radius:999px;
  background:rgba(255,214,150,.13);color:#ffd696;font-weight:600}
.sh-result{color:#7ee2a8;font-size:clamp(11px,1.5cqw,15px);min-height:1.2em;margin-top:6px}
.sh-seat{position:absolute;transform:translate(-50%,-50%);width:23%;min-width:150px;text-align:center}
.sh-plate{background:rgba(0,0,0,.42);border:1px solid rgba(255,255,255,.09);border-radius:10px;
  padding:5px 8px;backdrop-filter:blur(3px)}
.sh-name{display:block;color:#efe3d6;font-size:clamp(11px,1.3cqw,14px);font-weight:600;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sh-line{display:block;color:#c9b6a4;font-size:clamp(10px,1.2cqw,13px);margin-top:2px}
.sh-cards{display:flex;gap:3px;justify-content:center;margin:5px 0;flex-wrap:nowrap}
.sh-card{width:clamp(20px,2.6cqw,28px);aspect-ratio:5/7;border-radius:4px;background:#fdfaf3;
  color:#1c1c1c;display:flex;flex-direction:column;align-items:center;justify-content:center;
  font-size:clamp(10px,1.3cqw,14px);font-weight:700;line-height:1.05;box-shadow:0 1px 3px rgba(0,0,0,.45)}
.sh-card.red{color:#c0392b}
.sh-card.back{background:repeating-linear-gradient(45deg,#3c2b52,#3c2b52 4px,#2c1f3d 4px,#2c1f3d 8px);
  color:transparent;box-shadow:inset 0 0 0 1px rgba(255,255,255,.12)}
.sh-card.down{outline:1px solid rgba(120,200,255,.5)}
.sh-turn .sh-plate{border-color:#f4a63c;box-shadow:0 0 0 1px #f4a63c,0 0 14px rgba(244,166,60,.35)}
.sh-fold{opacity:.42}
.sh-fold .sh-card{filter:grayscale(1)}
.sh-win .sh-plate{border-color:#3ddc84;box-shadow:0 0 12px rgba(61,220,132,.45)}
.sh-bet{position:absolute;transform:translate(-50%,-50%);padding:1px 8px;border-radius:999px;
  background:rgba(255,214,150,.16);color:#ffd696;font-size:clamp(10px,1.2cqw,13px);font-weight:600}
.sh-btn{position:absolute;width:18px;height:18px;border-radius:50%;background:#e8e8e8;color:#222;
  font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center}
.sh-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
  color:#9b8877;font-size:13px}
`

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
}

function cardEl(code, opts) {
  const o = opts || {}
  const t = String(code || '')
  if (!t) return ''
  const suit = t[1] || ''
  const rank = RANK_CHAR[t[0]] || t[0]
  const cls = ['sh-card']
  if (RED_SUITS[suit]) cls.push('red')
  if (o.down) cls.push('down')
  return '<div class="' + cls.join(' ') + '"><span>' + esc(rank) + '</span><span>' + esc(SUIT_CHAR[suit] || suit) + '</span></div>'
}

function backEl() {
  return '<div class="sh-card back"><span>·</span></div>'
}

function parseHex(hex, fallback) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''))
  if (!m) return fallback
  const v = parseInt(m[1], 16)
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255]
}
function mix(c, target, t) {
  return c.map((x, i) => Math.round(x + (target[i] - x) * t))
}

export function create() {
  let stage = null
  let ready = false
  let names = {}
  let last = null

  function draw(frame) {
    const root = stage
    if (!root) return
    const wait = root.querySelector('.sh-wait')
    const stud = frame && frame.extra ? frame.extra.stud : undefined
    if (!stud) {
      if (wait) wait.style.display = 'flex'
      return
    }
    if (wait) wait.style.display = 'none'

    const seats = stud.seats || []
    const n = Math.max(1, seats.length)
    const metaEl = root.querySelector('.sh-street')
    const potEl = root.querySelector('.sh-pot')
    const resultEl = root.querySelector('.sh-result')
    const seatsEl = root.querySelector('.sh-seats')

    const streetName = STREET_LABEL[stud.streetName] || ''
    metaEl.textContent = [
      Number.isFinite(stud.handNo) ? '第 ' + (stud.handNo + 1) + ' 手' : '',
      streetName,
    ]
      .filter(Boolean)
      .join(' · ')
    potEl.textContent = stud.pot > 0 ? '底池 ' + stud.pot : ''

    const res = stud.lastResult
    const winners = new Set((res && res.winners) || [])
    const deltaOf = (seat) => {
      if (!res || !res.deltas) return 0
      const i = seats.findIndex((s) => s.seat === seat)
      return i >= 0 ? res.deltas[i] || 0 : 0
    }

    seatsEl.innerHTML = seats
      .map((s, i) => {
        const angle = 90 + (360 / n) * i
        const rad = (angle * Math.PI) / 180
        const cx = 50 + 37 * Math.cos(rad)
        const cy = 48 + 31 * Math.sin(rad)
        const bx = 50 + 15 * Math.cos(rad)
        const by = 48 + 13 * Math.sin(rad)
        const name = names[s.seat] != null ? names[s.seat] : '座位 ' + s.seat
        const turn = stud.toAct != null && stud.toAct === s.seat
        const cls = ['sh-seat']
        if (turn) cls.push('sh-turn')
        if (s.folded) cls.push('sh-fold')
        if (winners.has(s.seat)) cls.push('sh-win')

        // 牌面：摊牌亮全部；自己看得到自己的暗牌；对手暗牌扣着
        let cardHtml = ''
        if (s.folded) {
          cardHtml = ''
        } else if (s.revealed && s.cards && s.cards.length) {
          cardHtml = s.cards.map((c) => cardEl(c)).join('')
        } else {
          const up = (s.up || []).map((c) => cardEl(c)).join('')
          const downCount = Math.max(0, Number(s.cardsExpected || 0) - (s.up || []).length)
          let down = ''
          if (s.self && s.down && s.down.length) {
            down = s.down.map((c) => cardEl(c, { down: true })).join('')
          } else {
            down = Array.from({ length: downCount }, () => backEl()).join('')
          }
          cardHtml = down + up
        }

        const isDealer = stud.dealer === s.seat
        const delta = deltaOf(s.seat)
        const deltaHtml =
          winners.has(s.seat) && delta > 0 ? '<span style="color:#7ee2a8"> +' + delta + '</span>' : ''
        const plate =
          '<div class="sh-plate">' +
          '<span class="sh-name">' + esc(name) + '</span>' +
          '<span class="sh-line">' +
          '<span' + (s.allin && !s.folded ? ' style="color:#f4a63c"' : '') + '>' +
          (s.folded ? '弃牌' : s.allin ? '梭哈 ' + s.stack : s.stack) +
          '</span>' + deltaHtml +
          (s.made ? ' · ' + esc(s.made) : '') +
          '</span></div>'
        const cardsBlock = cardHtml ? '<div class="sh-cards">' + cardHtml + '</div>' : ''
        const upper = Math.sin(rad) < 0
        return (
          '<div class="' + cls.join(' ') + '" style="left:' + cx + '%;top:' + cy + '%">' +
          (upper ? plate + cardsBlock : cardsBlock + plate) +
          (isDealer ? '<div class="sh-btn" style="right:-10px;top:14px">D</div>' : '') +
          '</div>' +
          (s.bet > 0 ? '<div class="sh-bet" style="left:' + bx + '%;top:' + by + '%">' + s.bet + '</div>' : '')
        )
      })
      .join('')

    if (resultEl) {
      const settled = (res && res.winners) || []
      if (res && settled.length > 0 && (stud.pot || 0) === 0) {
        const who = settled.map((w) => (names[w] != null ? names[w] : '座位 ' + w)).join(' / ')
        const label = res.label && res.label !== 'fold' ? '（' + handLabel(res.label) + '）' : ''
        const gain = Math.max.apply(null, (res.deltas || [0]))
        resultEl.textContent = who + ' 赢 ' + gain + label
      } else {
        resultEl.textContent = ''
      }
    }
  }

  function handLabel(key) {
    const map = {
      high_card: '高牌', pair: '一对', two_pair: '两对', trips: '三条', straight: '顺子',
      flush: '同花', full_house: '葫芦', quads: '四条', straight_flush: '同花顺', fold: '弃牌收池',
    }
    return map[key] || key
  }

  return {
    mount(host, ctx) {
      const opts = ctx || {}
      names = opts.seatNames || {}
      host.innerHTML = ''
      const style = document.createElement('style')
      style.textContent = CSS
      const root = document.createElement('div')
      root.className = 'sh-root'
      root.setAttribute('data-sandbox', 'stud')
      const felt = mix(parseHex(opts.style && opts.style.board, [42, 28, 20]), [0, 0, 0], 0.25)
      root.style.setProperty('--sh-felt', 'rgb(' + felt.join(',') + ')')
      root.innerHTML =
        '<div class="sh-center"><div class="sh-meta"><span class="sh-street"></span>' +
        '<span class="sh-pot"></span></div><div class="sh-result"></div></div>' +
        '<div class="sh-seats"></div>' +
        '<div class="sh-wait">等待牌局开始…</div>'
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
      action: (a) => ACTION_LABEL[a] || a,
      event: (e) => (e === 'HAND_END' ? '本手结束' : e === 'DEAL' ? '发牌' : e === 'ANTE' ? '交底注' : null),
    },
  }
}

// ---- adapt：raw 帧 → ViewFrame（本游戏的 raw 形状由 games/showhand/engine.py 的 observe 决定）----
function baseStudFrame(v, size, ctx) {
  const src = v || {}
  const players = src.players || []
  const expected = Number(src.cards_per_player || 0)
  const seats = players.map((p, i) => ({
    seat: typeof p.seat === 'number' ? p.seat : i,
    stack: Number(p.stack != null ? p.stack : p.score != null ? p.score : 0),
    bet: Number(p.bet != null ? p.bet : 0),
    folded: Boolean(p.folded),
    allin: Boolean(p.allin),
    up: p.up || [],
    cards: p.cards || [],
    revealed: Array.isArray(p.cards) && p.cards.length >= 5,
    cardsExpected: expected,
  }))
  const stud = {
    handNo: Number(src.hand_no != null ? src.hand_no : NaN),
    street: Number(src.street != null ? src.street : 0),
    streetName: src.street_name || '',
    pot: Number(src.pot != null ? src.pot : 0),
    currentBet: Number(src.current_bet != null ? src.current_bet : 0),
    toAct: typeof src.to_act === 'number' ? src.to_act : null,
    dealer: typeof src.dealer === 'number' ? src.dealer : -1,
    seats,
    lastResult: src.last_result || null,
  }
  return { size, players: [], food: [], extra: { stud } }
}

export const adapt = {
  live(raw, ctx) {
    const f = baseStudFrame(raw, ctx.size, ctx)
    const priv = raw && raw.private
    const seatNo = Number(priv && priv.seat != null ? priv.seat : raw && raw.you != null ? raw.you : 0)
    const stud = f.extra.stud
    const me = stud.seats.find((s) => s.seat === seatNo)
    if (me) {
      me.self = true
      me.down = (priv && priv.hole) || []
      if (priv && priv.up && priv.up.length && !me.up.length) me.up = priv.up
      if (priv && priv.made_hand) me.made = priv.made_hand
    }
    return f
  },
  replay(rawTurn, ctx) {
    // 回放每个座位一份自己视角：visible 相同、private 各异，合起来是上帝视角
    let visible
    const downs = {}
    const ups = {}
    for (const o of rawTurn.obs || []) {
      const v = o.visible
      if (!visible && v && v.players && v.players.length) visible = v
      const p = o.private
      if (p && p.hole && p.hole.length) downs[o.seat] = p.hole
      if (p && p.up && p.up.length) ups[o.seat] = p.up
    }
    const f = baseStudFrame(visible, ctx.size, ctx)
    const stud = f.extra.stud
    for (const s of stud.seats) {
      if (downs[s.seat]) {
        s.self = true
        s.down = downs[s.seat]
        if (ups[s.seat] && !s.up.length) s.up = ups[s.seat]
      }
    }
    return f
  },
}
