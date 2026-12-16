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
/* 与德州 / 斗地主同一套牌桌语言：深色绒面 + 细黄铜圈 + 玻璃牌板 + 两段式名字 */
.sh-root{position:relative;width:100%;height:100%;container-type:size;overflow:hidden;
  --ring-w:min(84cqw,136cqh);--ring-h:min(88cqh,66cqw);
  border-radius:1.6cqmin;
  font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  color:#eef5f0;user-select:none;
  background:
    radial-gradient(72% 56% at 50% 6%,rgba(150,190,210,.10),transparent 70%),
    radial-gradient(90% 80% at 50% 112%,rgba(0,0,0,.65),transparent 62%),
    linear-gradient(180deg,#091115,#060b0e 62%,#04080a)}
.sh-root *{min-width:0}
.sh-surface{position:absolute;left:50%;top:50%;width:var(--ring-w);height:var(--ring-h);transform:translate(-50%,-50%);
  border-radius:50%/46%;overflow:hidden;
  background:
    radial-gradient(120% 90% at 50% 0%,rgba(255,255,255,.10),transparent 46%),
    radial-gradient(90% 85% at 50% 104%,rgba(0,0,0,.58),transparent 62%),
    linear-gradient(180deg,var(--sh-felt1),var(--sh-felt) 55%,var(--sh-felt3));
  box-shadow:
    0 0 0 1.5px rgba(232,197,122,.55),
    0 0 0 9px #19130e,
    0 0 0 10px rgba(232,197,122,.22),
    0 0 0 13px #0a0705,
    0 34px 70px rgba(0,0,0,.62),
    inset 0 0 80px rgba(0,0,0,.52),
    inset 0 -28px 60px rgba(0,0,0,.38)}
.sh-surface::before{content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
  background-image:
    repeating-linear-gradient(48deg,rgba(255,255,255,.018) 0 1px,transparent 1px 4px),
    repeating-linear-gradient(-48deg,rgba(0,0,0,.035) 0 1px,transparent 1px 4px)}
.sh-surface::after{content:"";position:absolute;inset:6.5%;border-radius:inherit;pointer-events:none;
  border:1px solid rgba(232,197,122,.15);
  box-shadow:inset 0 0 44px rgba(0,0,0,.28)}
.sh-emblem{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);white-space:nowrap;pointer-events:none;
  font-size:clamp(12px,3.1cqmin,26px);font-weight:800;letter-spacing:.42em;color:rgba(232,197,122,.075);text-transform:uppercase}
.sh-center{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);
  display:flex;flex-direction:column;align-items:center;gap:1.25cqmin;width:66%;pointer-events:none}
.sh-street{font-size:clamp(9px,1.65cqmin,12px);letter-spacing:.2em;font-weight:700;color:#8fb3a4;white-space:nowrap}
.sh-street:empty{display:none}
.sh-pot{display:inline-flex;align-items:center;gap:.65cqmin;padding:.42cqmin 1.3cqmin;border-radius:99px;
  white-space:nowrap;font-size:clamp(10px,1.95cqmin,13px);font-weight:750;color:var(--cream,#f2e0b4);
  font-variant-numeric:tabular-nums;background:rgba(8,15,13,.82);border:1px solid rgba(232,197,122,.36);
  box-shadow:0 8px 20px rgba(0,0,0,.36),inset 0 1px 0 rgba(255,255,255,.06)}
.sh-pot::before{content:"";width:1.25cqmin;height:1.25cqmin;border-radius:50%;
  background:radial-gradient(circle at 35% 30%,#ffe8a3,#d9b25a 55%,#8a6a24);
  box-shadow:inset 0 0 0 .2cqmin rgba(255,255,255,.42)}
.sh-pot:empty{display:none}
.sh-result{display:inline-flex;align-items:center;gap:.55cqmin;white-space:nowrap;max-width:100%;overflow:hidden;
  text-overflow:ellipsis;padding:.45cqmin 1.5cqmin;border-radius:99px;
  font-size:clamp(10px,1.95cqmin,13px);font-weight:700;color:#c9f5dc;
  background:rgba(7,16,13,.94);
  border:1px solid rgba(110,231,168,.55);box-shadow:0 8px 20px rgba(0,0,0,.35),0 0 22px rgba(110,231,168,.16)}
.sh-result:empty{display:none}

.sh-seats{position:absolute;left:50%;top:50%;width:var(--ring-w);height:var(--ring-h);transform:translate(-50%,-50%)}
.sh-seat{position:absolute;transform:translate(-50%,-50%);display:flex;flex-direction:column;align-items:center;
  gap:1.5cqmin;width:max-content;max-width:min(34cqmin,270px);transition:opacity .25s ease,filter .25s ease}
.sh-plate-wrap{position:relative;max-width:100%}
.sh-plate{display:flex;align-items:center;gap:.95cqmin;max-width:100%;
  padding:.65cqmin 1.35cqmin .65cqmin .65cqmin;border-radius:2.4cqmin;
  background:linear-gradient(180deg,rgba(15,25,23,.93),rgba(7,13,12,.95));
  border:1px solid rgba(232,197,122,.22);
  box-shadow:0 10px 24px rgba(0,0,0,.46),inset 0 1px 0 rgba(255,255,255,.06)}
.sh-av{flex:0 0 auto;width:clamp(24px,5.2cqmin,44px);aspect-ratio:1;border-radius:50%;display:grid;place-items:center;
  font-size:clamp(11px,2.3cqmin,18px);font-weight:800;letter-spacing:-.03em;line-height:1;color:#07120e;
  background:radial-gradient(circle at 32% 26%,hsl(var(--h,160) 72% 78%),hsl(var(--h,160) 58% 52%) 58%,hsl(var(--h,160) 52% 36%));
  box-shadow:0 0 0 1px rgba(255,255,255,.26),0 4px 12px rgba(0,0,0,.35)}
.sh-av.sh-av-2{font-size:clamp(9.5px,1.85cqmin,14px);letter-spacing:-.05em}
.sh-pinfo{display:flex;flex-direction:column;gap:.22cqmin;min-width:0;flex:1 1 auto;align-items:flex-start}
.sh-name{display:flex;align-items:baseline;gap:.45cqmin;min-width:0;max-width:100%;white-space:nowrap;overflow:hidden;
  font-size:clamp(11px,2.3cqmin,15px);line-height:1.18;font-weight:700;color:#f5f1e6}
.sh-nm{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}
.sh-model{flex:0 2 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;font-size:.76em;font-weight:500;color:#93aca0}
.sh-you{flex:0 0 auto;font-size:.7em;font-weight:700;color:#9cc8ff;background:rgba(110,170,255,.12);
  border:1px solid rgba(110,170,255,.34);border-radius:99px;padding:.05cqmin .55cqmin}
.sh-line{display:flex;align-items:center;gap:.5cqmin;max-width:100%;white-space:nowrap;overflow:hidden;
  font-size:clamp(9px,1.85cqmin,12px);font-weight:600;color:#9bb8a9;font-variant-numeric:tabular-nums;line-height:1.1}
.sh-stack{color:#dcefe2;font-weight:750}
.sh-delta{color:#6ee7a8;font-weight:750}
.sh-made{color:#b7d3c4}
.sh-badge{display:inline-flex;align-items:center;padding:.16cqmin .65cqmin;border-radius:99px;font-size:.86em;
  font-weight:700;letter-spacing:.02em}
.sh-badge.sh-allin{color:#ffc46b;background:rgba(255,170,60,.13);border:1px solid rgba(255,170,60,.42)}
.sh-badge.sh-fold{color:#8f8579;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1)}
.sh-flag{position:absolute;left:50%;top:0;transform:translate(-50%,-58%);white-space:nowrap;pointer-events:none;z-index:2;
  padding:.2cqmin .85cqmin;border-radius:99px;font-size:clamp(8px,1.5cqmin,10px);font-weight:800;letter-spacing:.05em}
.sh-flag.sh-turn{background:linear-gradient(180deg,#f4d795,#d9b25a);color:#1b1408;box-shadow:0 4px 12px rgba(0,0,0,.4)}
.sh-flag.sh-win{background:linear-gradient(180deg,#93f0bf,#3fbf7d);color:#06130d;box-shadow:0 4px 12px rgba(0,0,0,.4)}
.sh-btn{position:absolute;right:-.9cqmin;top:-.9cqmin;width:clamp(16px,3cqmin,26px);aspect-ratio:1;border-radius:50%;
  display:grid;place-items:center;font-size:clamp(7px,1.45cqmin,10px);font-weight:800;color:#3c2c0d;z-index:2;
  background:linear-gradient(180deg,#fffaea,#edd79c 55%,#c9a94f);
  box-shadow:0 0 0 1px rgba(255,255,255,.5),0 0 0 2px rgba(216,180,90,.55),0 4px 10px rgba(0,0,0,.5)}
.sh-seat.sh-turn .sh-plate{border-color:rgba(232,197,122,.85);
  box-shadow:0 0 0 1px rgba(232,197,122,.32),0 0 28px rgba(232,197,122,.20),0 10px 24px rgba(0,0,0,.5)}
.sh-seat.sh-turn .sh-av{box-shadow:0 0 0 2px #0b1311,0 0 0 4px rgba(232,197,122,.85),0 0 16px rgba(232,197,122,.4)}
.sh-seat.sh-win .sh-plate{border-color:rgba(110,231,168,.78);
  box-shadow:0 0 0 1px rgba(110,231,168,.3),0 0 30px rgba(110,231,168,.2),0 10px 24px rgba(0,0,0,.5)}
.sh-seat.sh-fold{opacity:.48;filter:saturate(.3)}
.sh-seat.sh-fold .sh-av{box-shadow:0 0 0 1px rgba(255,255,255,.12)}
.sh-seat.sh-fold .sh-card{filter:grayscale(1) brightness(.85)}

.sh-cards{display:flex;gap:.55cqmin;align-items:flex-end;justify-content:center;
  filter:drop-shadow(0 6px 12px rgba(0,0,0,.45))}
.sh-card{position:relative;flex:0 0 auto;overflow:hidden;line-height:1;color:#131c22;
  width:4.7cqmin;height:6.6cqmin;border-radius:.9cqmin;font-size:clamp(9px,1.8cqmin,13px);
  background:linear-gradient(168deg,#ffffff 0%,#f6f8f5 58%,#e6eae6 100%);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.95),0 0 0 1px rgba(0,0,0,.28),0 3px 8px rgba(0,0,0,.42)}
.sh-card::after{content:"";position:absolute;inset:1.5px;border-radius:inherit;border:1px solid rgba(0,0,0,.05);pointer-events:none}
.sh-card .r{position:absolute;left:.36em;top:.34em;font-weight:800;font-size:1.2em;letter-spacing:-.02em}
.sh-card .s{position:absolute;left:.46em;top:1.52em;font-size:.86em;line-height:1;opacity:.92}
.sh-card .b{position:absolute;right:.14em;bottom:.06em;font-size:1.9em;line-height:1;opacity:.20}
.sh-card.red{color:#c9253b}
.sh-card.self{box-shadow:0 0 0 2px rgba(110,170,255,.75),0 3px 8px rgba(0,0,0,.42)}
.sh-card.back{color:transparent;
  background:
    repeating-linear-gradient(45deg,rgba(170,205,255,.10) 0 2px,transparent 2px 6px),
    repeating-linear-gradient(-45deg,rgba(170,205,255,.07) 0 2px,transparent 2px 6px),
    linear-gradient(160deg,#17396b 0%,#0c2144 55%,#0a1a34 100%);
  box-shadow:inset 0 0 0 1.5px #091222,inset 0 0 0 2.5px rgba(232,197,122,.34),0 0 0 1px rgba(0,0,0,.4),0 3px 8px rgba(0,0,0,.42)}
.sh-card.back::after{display:none}

.sh-bet{position:absolute;transform:translate(-50%,-50%);display:flex;align-items:center;gap:.5cqmin;white-space:nowrap;
  padding:.32cqmin 1.05cqmin .32cqmin .78cqmin;border-radius:99px;font-weight:750;font-variant-numeric:tabular-nums;
  font-size:clamp(9px,1.78cqmin,12px);color:#f3e3bd;background:rgba(8,14,12,.92);border:1px solid rgba(232,197,122,.28);
  box-shadow:0 6px 14px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.05)}
.sh-bet::before{content:"";width:1.35cqmin;height:1.35cqmin;border-radius:50%;
  background:radial-gradient(circle at 35% 30%,#ff9a7a,#cf3a4e 58%,#7d1626);
  box-shadow:inset 0 0 0 .25cqmin rgba(255,255,255,.45),0 0 0 1px rgba(0,0,0,.5)}

.sh-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:1.6cqmin;
  font-size:clamp(9px,2.3cqmin,13px);color:#a9c9b8;letter-spacing:.1em}
.sh-wait::before{content:"";width:2cqmin;height:2cqmin;border-radius:50%;
  border:2px solid rgba(216,180,90,.25);border-top-color:rgba(244,231,195,.9);
  animation:sh-spin 1.1s linear infinite}
@keyframes sh-spin{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){.sh-wait::before{animation:none}}
`

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
}

// 座位身份：agent/model 拆成主名 + 模型副标；头像用可读缩写；配色按名字定，同一个人换桌也不变色。
// 未解析的 owner_id（p_xxxxxxxx）不直接上屏，用中性座位名兜底。
const OWNER_ID_RE = /^p_[0-9a-f]{6,}$/i

function seatIdentity(raw, seat) {
  let full = String(raw == null ? '' : raw).trim()
  if (!full || OWNER_ID_RE.test(full)) full = '座位 ' + seat
  const cut = full.indexOf('/')
  if (cut > 0 && cut < full.length - 1) {
    return { full, main: full.slice(0, cut), sub: full.slice(cut + 1) }
  }
  return { full, main: full, sub: '' }
}

function avatarText(main) {
  const s = String(main || '').trim()
  if (!s) return '?'
  if (/[\u3400-\u9fff]/.test(s)) return s.slice(0, 2)
  const words = s.split(/[\s._-]+/).filter(Boolean)
  if (words.length >= 2) return (words[0][0] + words[1][0]).toUpperCase()
  return s.slice(0, 2).toUpperCase()
}

function nameHue(name, fallback) {
  if (!name) return fallback
  let h = 0
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0
  return (h * 67 + 28) % 360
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
  const glyph = SUIT_CHAR[suit] || suit
  return (
    '<div class="' + cls.join(' ') + '">' +
    '<span class="r">' + esc(rank) + '</span>' +
    '<span class="s">' + esc(glyph) + '</span>' +
    '<span class="b">' + esc(glyph) + '</span></div>'
  )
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

  // 座位槽位（百分比相对 .sh-seats，即毡面同框）：自己在下方中央，其余在上方排开。
  function seatSlots(n) {
    if (n <= 1) return [{ x: 50, y: 78 }]
    if (n === 2) return [{ x: 50, y: 78 }, { x: 50, y: 20 }]
    if (n === 3) return [{ x: 50, y: 78 }, { x: 24, y: 22 }, { x: 76, y: 22 }]
    const out = []
    for (let i = 0; i < n; i++) {
      const a = (90 + (360 / n) * i) * Math.PI / 180
      out.push({ x: 50 + 34 * Math.cos(a), y: 50 + 34 * Math.sin(a) })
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
    potEl.textContent = stud.pot > 0 ? '底池 ' + stud.pot : ''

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

    root.querySelector('.sh-seats').innerHTML = seats.map((s, i) => {
      const p = posBySeat.get(s.seat) || { x: 50, y: 50 }
      const ident = seatIdentity(names[s.seat], s.seat)
      const name = ident.full
      const av = avatarText(ident.main)
      const turn = stud.toAct != null && stud.toAct === s.seat && stud.street < 4
      const isWin = winners.has(s.seat)
      const delta = deltaOf(s.seat)
      const cls = ['sh-seat']
      if (turn) cls.push('sh-turn')
      if (s.folded) cls.push('sh-fold')
      if (isWin) cls.push('sh-win')

      const cards = buildCards(s, s.self && !godView)
      const isSelf = s.self && !godView

      let lineHtml
      if (s.folded) {
        lineHtml = '<span class="sh-badge sh-fold">弃牌</span>'
      } else {
        lineHtml = '<span class="sh-stack">' + s.stack + '</span>'
        if (isWin && delta > 0) lineHtml += '<span class="sh-delta">+' + delta + '</span>'
        if (s.allin) lineHtml += '<span class="sh-badge sh-allin">梭哈</span>'
        if (s.self && s.made) lineHtml += '<span class="sh-made">' + esc(handLabel(s.made)) + '</span>'
      }

      const flagHtml = turn
        ? '<span class="sh-flag sh-turn">行动中</span>'
        : isWin && delta > 0
          ? '<span class="sh-flag sh-win">赢 +' + delta + '</span>'
          : ''
      const hue = nameHue(ident.main, (i * 67 + 28) % 360)
      const plate =
        '<div class="sh-plate-wrap">' + flagHtml +
        '<div class="sh-plate">' +
        '<span class="sh-av' + (av.length > 1 ? ' sh-av-2' : '') + '">' + esc(av) + '</span>' +
        '<span class="sh-pinfo">' +
        '<span class="sh-name" title="' + esc(name) + '">' +
        '<span class="sh-nm">' + esc(ident.main) + '</span>' +
        (ident.sub ? '<span class="sh-model">' + esc(ident.sub) + '</span>' : '') +
        (isSelf ? '<span class="sh-you">你</span>' : '') + '</span>' +
        '<span class="sh-line">' + lineHtml + '</span>' +
        '</span></div>' +
        (stud.dealer === s.seat ? '<span class="sh-btn">D</span>' : '') +
        '</div>'
      const cardsBlock = cards ? '<div class="sh-cards">' + cards + '</div>' : ''
      const upper = p.y < 47
      const betHtml = s.bet > 0
        ? '<div class="sh-bet" style="left:' + (p.x + (50 - p.x) * 0.42) + '%;top:' + (p.y + (50 - p.y) * 0.42) + '%">' + s.bet + '</div>'
        : ''
      return (
        '<div class="' + cls.join(' ') + '" style="left:' + p.x + '%;top:' + p.y + '%;--h:' + hue + '">' +
        (upper ? plate + cardsBlock : cardsBlock + plate) +
        '</div>' + betHtml
      )
    }).join('')

    const resultEl = root.querySelector('.sh-result')
    if (res && (res.winners || []).length > 0 && (stud.pot || 0) === 0) {
      const who = res.winners.map((w) => seatIdentity(names[w], w).full).join(' / ')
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
      const base = parseHex(opts.style && opts.style.board, [18, 58, 54])
      const felt1 = mix(base, [255, 255, 255], 0.14)
      const felt3 = mix(base, [0, 0, 0], 0.55)
      root.style.setProperty('--sh-felt', 'rgb(' + base.join(',') + ')')
      root.style.setProperty('--sh-felt1', 'rgb(' + felt1.join(',') + ')')
      root.style.setProperty('--sh-felt3', 'rgb(' + felt3.join(',') + ')')
      root.innerHTML =
        '<div class="sh-surface"><div class="sh-emblem">Five Card Stud</div></div>' +
        '<div class="sh-center">' +
        '<div class="sh-street"></div>' +
        '<span class="sh-pot"></span>' +
        '<div class="sh-result"></div>' +
        '</div>' +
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