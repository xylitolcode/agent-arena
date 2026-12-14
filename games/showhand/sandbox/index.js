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
const HAND_LABEL = {
  high_card: '高牌',
  pair: '一对',
  two_pair: '两对',
  trips: '三条',
  straight: '顺子',
  flush: '同花',
  full_house: '葫芦',
  quads: '四条',
  straight_flush: '同花顺',
  fold: '弃牌收池',
}

const CSS = `
.sh-root{position:relative;width:100%;min-width:680px;height:100%;min-height:480px;
  container-type:size;overflow:hidden;border-radius:20px;font-family:system-ui,-apple-system,"PingFang SC",sans-serif;
  background:radial-gradient(ellipse at 50% 42%,#12201a 0%,#0a120e 70%,#050806 100%);
  box-shadow:inset 0 0 0 1px rgba(255,255,255,.04),inset 0 0 70px rgba(0,0,0,.6)}
.sh-felt{position:absolute;left:50%;top:46%;width:80%;height:64%;transform:translate(-50%,-50%);
  border-radius:50%;background:radial-gradient(ellipse at 50% 42%,var(--sh-felt,#274a37) 0%,#173024 62%,#0f2018 100%);
  box-shadow:inset 0 0 0 7px rgba(6,14,10,.7),inset 0 0 28px rgba(0,0,0,.55),0 12px 34px rgba(0,0,0,.5)}
.sh-felt::after{content:"";position:absolute;inset:11px;border-radius:50%;border:1px dashed rgba(255,255,255,.07)}
.sh-center{position:absolute;left:50%;top:46%;transform:translate(-50%,-50%);text-align:center;width:42%}
.sh-street{color:#e3efe0;font-size:clamp(12px,1.5cqw,16px);letter-spacing:.03em;font-weight:600;text-shadow:0 1px 2px rgba(0,0,0,.6)}
.sh-pot{margin-top:6px;display:none;align-items:center;gap:6px;padding:3px 12px;border-radius:999px;
  background:rgba(0,0,0,.34);border:1px solid rgba(255,214,150,.4);color:#ffd696;font-weight:700;font-size:clamp(12px,1.5cqw,16px)}
.sh-pot .chip{width:12px;height:12px;border-radius:50%;background:radial-gradient(#ffe4a3,#b8860b);box-shadow:0 0 0 2px rgba(0,0,0,.35)}
.sh-result{margin-top:8px;color:#7ee2a8;font-size:clamp(11px,1.3cqw,14px);min-height:1.2em;font-weight:600}
.sh-seat{position:absolute;transform:translate(-50%,-50%);text-align:center;width:clamp(160px,26cqw,220px)}
.sh-plate{background:rgba(8,12,10,.62);border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:6px 10px;backdrop-filter:blur(4px)}
.sh-name{display:block;color:#f1e7da;font-size:clamp(11px,1.2cqw,14px);font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sh-line{display:flex;gap:8px;justify-content:center;flex-wrap:wrap;color:#c9b6a4;font-size:clamp(10px,1.05cqw,12px);margin-top:3px}
.sh-stack{color:#ffd696;font-weight:700}
.sh-badge{display:none;margin-top:4px;font-size:10px;color:#0b0b0b;background:#f4a63c;border-radius:999px;padding:1px 8px;font-weight:700}
.sh-cards{display:flex;gap:4px;justify-content:center;margin:6px 0}
.sh-card{width:clamp(26px,3.4cqw,40px);aspect-ratio:5/7;border-radius:6px;background:linear-gradient(#fffdf8,#efe7d7);
  color:#1a1a1a;display:flex;flex-direction:column;align-items:center;justify-content:center;font-weight:800;line-height:1;
  box-shadow:0 2px 5px rgba(0,0,0,.5);border:1px solid rgba(0,0,0,.12)}
.sh-card .r{font-size:clamp(12px,1.5cqw,18px)}
.sh-card .s{font-size:clamp(12px,1.6cqw,20px);margin-top:1px}
.sh-card.red{color:#c0392b}
.sh-card.back{background:repeating-linear-gradient(45deg,#3c2b52,#3c2b52 5px,#2c1f3d 5px,#2c1f3d 10px);
  box-shadow:inset 0 0 0 2px rgba(255,255,255,.14),0 2px 5px rgba(0,0,0,.5)}
.sh-card.self{box-shadow:0 0 0 2px #4f9cff,0 3px 9px rgba(0,0,0,.55)}
.sh-turn .sh-plate{border-color:#f4a63c;animation:sh-pulse 1.3s ease-in-out infinite}
.sh-turn .sh-badge{display:inline-block}
@keyframes sh-pulse{0%,100%{box-shadow:0 0 0 1px #f4a63c,0 0 10px rgba(244,166,60,.3)}50%{box-shadow:0 0 0 2px #f4a63c,0 0 22px rgba(244,166,60,.62)}}
.sh-fold{opacity:.5}
.sh-fold .sh-card{filter:grayscale(1) brightness(.85)}
.sh-win .sh-plate{border-color:#3ddc84;box-shadow:0 0 0 1px #3ddc84,0 0 16px rgba(61,220,132,.5)}
.sh-win .sh-card{box-shadow:0 0 0 1px #3ddc84,0 3px 10px rgba(61,220,132,.4)}
.sh-bet{position:absolute;transform:translate(-50%,-50%);padding:2px 9px;border-radius:999px;
  background:rgba(0,0,0,.5);border:1px solid rgba(255,214,150,.4);color:#ffd696;font-size:clamp(10px,1.1cqw,13px);font-weight:700;white-space:nowrap}
.sh-btn{position:absolute;width:20px;height:20px;border-radius:50%;background:#f4f4f4;color:#111;font-size:11px;font-weight:800;
  display:flex;align-items:center;justify-content:center;box-shadow:0 1px 3px rgba(0,0,0,.5)}
.sh-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#9b8877;font-size:14px}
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
  if (o.self) cls.push('self')
  return '<div class="' + cls.join(' ') + '"><span class="r">' + esc(rank) + '</span><span class="s">' + esc(SUIT_CHAR[suit] || suit) + '</span></div>'
}

function backEl() {
  return '<div class="sh-card back"></div>'
}

function handLabel(key) {
  return HAND_LABEL[key] || key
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

  // 座位槽位：自己在下方中央，其余在上方排开；>3 退回环形均布。
  function seatSlots(n) {
    if (n <= 1) return [{ x: 50, y: 80 }]
    if (n === 2) return [{ x: 50, y: 82 }, { x: 50, y: 18 }]
    if (n === 3) return [{ x: 50, y: 82 }, { x: 24, y: 20 }, { x: 76, y: 20 }]
    const out = []
    for (let i = 0; i < n; i++) {
      const a = (90 + (360 / n) * i) * Math.PI / 180
      out.push({ x: 50 + 38 * Math.cos(a), y: 47 + 34 * Math.sin(a) })
    }
    return out
  }

  // 单人牌面：暗牌（自己看正面、对手看背面）+ 明牌，按发牌位 暗-明-明-明-暗 排列；摊牌亮全部。
  function buildCards(s, markSelf) {
    if (s.revealed && s.cards && s.cards.length) {
      return s.cards.map((c) => cardEl(c)).join('')
    }
    const up = s.up || []
    const exp = Number(s.cardsExpected || 0)
    if (exp <= 0) return up.map((c) => cardEl(c)).join('')
    const downFace = s.self && s.down && s.down.length ? s.down.slice() : []
    let html = ''
    let upIdx = 0
    let downSeen = 0
    for (let pos = 0; pos < exp; pos++) {
      const isDown = pos === 0 || (exp >= 5 && pos === exp - 1)
      if (isDown) {
        if (downFace[downSeen] !== undefined) html += cardEl(downFace[downSeen++], { self: markSelf })
        else html += backEl()
      } else {
        const c = up[upIdx++]
        html += c ? cardEl(c) : backEl()
      }
    }
    return html
  }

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
    const streetName = STREET_LABEL[stud.streetName] || ''
    root.querySelector('.sh-street').textContent = [
      Number.isFinite(stud.handNo) ? '第 ' + (stud.handNo + 1) + ' 手' : '',
      streetName,
    ].filter(Boolean).join(' · ')

    const potEl = root.querySelector('.sh-pot')
    if (stud.pot > 0) {
      potEl.innerHTML = '<span class="chip"></span>底池 ' + stud.pot
      potEl.style.display = 'inline-flex'
    } else {
      potEl.style.display = 'none'
    }

    const res = stud.lastResult
    const winners = new Set((res && res.winners) || [])
    const deltaOf = (seat) => {
      if (!res || !res.deltas) return 0
      const i = seats.findIndex((s) => s.seat === seat)
      return i >= 0 ? res.deltas[i] || 0 : 0
    }

    const slots = seatSlots(n)
    // 上帝视角（回放：多个座位都看得到暗牌）不标「你」、不套蓝框；单人视角（live 玩家）才标。
    const godView = seats.filter((s) => s.self && s.down && s.down.length).length > 1
    const selfSeat = seats.find((s) => s.self)
    const ordered = selfSeat ? [selfSeat, ...seats.filter((s) => s !== selfSeat)] : seats.slice()
    const posBySeat = new Map()
    ordered.forEach((s, idx) => posBySeat.set(s.seat, slots[idx] || { x: 50, y: 50 }))

    root.querySelector('.sh-seats').innerHTML = seats.map((s) => {
      const p = posBySeat.get(s.seat) || { x: 50, y: 50 }
      const name = names[s.seat] != null ? names[s.seat] : '座位 ' + s.seat
      const turn = stud.toAct != null && stud.toAct === s.seat && stud.street < 4
      const cls = ['sh-seat']
      if (turn) cls.push('sh-turn')
      if (s.folded) cls.push('sh-fold')
      if (winners.has(s.seat)) cls.push('sh-win')

      const cards = buildCards(s, s.self && !godView)
      const delta = deltaOf(s.seat)
      const deltaHtml = winners.has(s.seat) && delta > 0 ? '<span style="color:#7ee2a8;font-weight:700">+' + delta + '</span>' : ''
      const stackHtml = s.folded
        ? '<span class="sh-stack" style="color:#8a7a6a">弃牌</span>'
        : '<span class="sh-stack">' + s.stack + '</span>' + (s.allin ? '<span style="color:#f4a63c">梭哈</span>' : '')
      const madeHtml = s.self && s.made ? '<span>' + esc(handLabel(s.made)) + '</span>' : ''
      const plate =
        '<div class="sh-plate">' +
        '<span class="sh-name">' + esc(name) + (s.self && !godView ? ' <span style="color:#6fb0ff">· 你</span>' : '') + '</span>' +
        '<span class="sh-line">' + stackHtml + deltaHtml + madeHtml + '</span>' +
        '<span class="sh-badge">行动中</span>' +
        '</div>'
      const cardsBlock = cards ? '<div class="sh-cards">' + cards + '</div>' : ''
      const upper = p.y < 47
      const inner =
        '<div style="position:relative;display:inline-block">' +
        (upper ? plate + cardsBlock : cardsBlock + plate) +
        (stud.dealer === s.seat ? '<div class="sh-btn" style="right:-8px;top:8px">D</div>' : '') +
        '</div>'
      const betHtml = s.bet > 0
        ? '<div class="sh-bet" style="left:' + (p.x + (50 - p.x) * 0.42) + '%;top:' + (p.y + (47 - p.y) * 0.42) + '%">' + s.bet + '</div>'
        : ''
      return '<div class="' + cls.join(' ') + '" style="left:' + p.x + '%;top:' + p.y + '%">' + inner + '</div>' + betHtml
    }).join('')

    const resultEl = root.querySelector('.sh-result')
    if (res && (res.winners || []).length > 0 && (stud.pot || 0) === 0) {
      const who = res.winners.map((w) => (names[w] != null ? names[w] : '座位 ' + w)).join(' / ')
      const label = res.label && res.label !== 'fold' ? '（' + handLabel(res.label) + '）' : ''
      const gain = Math.max.apply(null, (res.deltas || [0]).concat([0]))
      resultEl.textContent = who + ' 赢 ' + gain + label
    } else {
      resultEl.textContent = ''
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
      root.className = 'sh-root'
      root.setAttribute('data-sandbox', 'stud')
      const felt = mix(parseHex(opts.style && opts.style.board, [39, 74, 55]), [0, 0, 0], 0.18)
      root.style.setProperty('--sh-felt', 'rgb(' + felt.join(',') + ')')
      root.innerHTML =
        '<div class="sh-felt"></div>' +
        '<div class="sh-center"><div class="sh-street"></div><div><span class="sh-pot"></span></div><div class="sh-result"></div></div>' +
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
    const stud = f.extra.stud
    // 只认 private.seat 判「我是谁」：观战帧没有 private（平台只给座位发底牌），
    // 用 raw.you 兜底会把观众误标成 0 号座位、还给他套蓝框。
    const seatNo = priv && priv.seat != null ? Number(priv.seat) : null
    const me = seatNo == null ? null : stud.seats.find((s) => s.seat === seatNo)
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
