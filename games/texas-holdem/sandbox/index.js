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

// 牌桌铺满宿主：容器宽高由平台页给，内部一律用 cqmin（容器短边 1%）+ 少量 clamp，
// 座位牌板有宽度上限、贴边不越出桌沿，名字只在牌板内部省略。
const CSS = `
.pk-root{position:relative;width:100%;height:100%;container-type:size;overflow:hidden;
  --ring-w:min(94cqw,146cqh);--ring-h:min(90cqh,72cqw);
  border-radius:1.6cqmin;
  font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  color:#eef5f0;user-select:none;
  background:
    radial-gradient(72% 56% at 50% 6%,rgba(150,190,210,.10),transparent 70%),
    radial-gradient(90% 80% at 50% 112%,rgba(0,0,0,.65),transparent 62%),
    linear-gradient(180deg,#091115,#060b0e 62%,#04080a)}
.pk-root *{min-width:0}
/* 桌面：深色绒面 + 细黄铜圈，不要厚木纹抢戏 */
.pk-surface{position:absolute;left:50%;top:50%;width:var(--ring-w);height:var(--ring-h);transform:translate(-50%,-50%);
  border-radius:50%/46%;overflow:hidden;
  background:
    radial-gradient(120% 90% at 50% 0%,rgba(255,255,255,.10),transparent 46%),
    radial-gradient(90% 85% at 50% 104%,rgba(0,0,0,.58),transparent 62%),
    linear-gradient(180deg,var(--felt1),var(--felt2) 55%,var(--felt3));
  box-shadow:
    0 0 0 1.5px rgba(232,197,122,.55),
    0 0 0 9px #19130e,
    0 0 0 10px rgba(232,197,122,.22),
    0 0 0 13px #0a0705,
    0 34px 70px rgba(0,0,0,.62),
    inset 0 0 80px rgba(0,0,0,.52),
    inset 0 -28px 60px rgba(0,0,0,.38)}
.pk-surface::before{content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
  background-image:
    repeating-linear-gradient(48deg,rgba(255,255,255,.018) 0 1px,transparent 1px 4px),
    repeating-linear-gradient(-48deg,rgba(0,0,0,.035) 0 1px,transparent 1px 4px)}
.pk-surface::after{content:"";position:absolute;inset:6.5%;border-radius:inherit;pointer-events:none;
  border:1px solid rgba(232,197,122,.15);
  box-shadow:inset 0 0 44px rgba(0,0,0,.28)}
.pk-emblem{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);white-space:nowrap;pointer-events:none;
  font-size:clamp(12px,3.1cqmin,26px);font-weight:800;letter-spacing:.42em;color:rgba(232,197,122,.075)}
/* 座位环与毡面同框同尺寸：座位/下注的百分比坐标都相对这块 */
.pk-seats{position:absolute;left:50%;top:50%;width:var(--ring-w);height:var(--ring-h);transform:translate(-50%,-50%)}
/* 中央三层信息：街道 → 公共牌 → 底池 → 结算条 */
.pk-center{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);
  display:flex;flex-direction:column;align-items:center;gap:1.25cqmin;width:66%;pointer-events:none}
.pk-street{font-size:clamp(9px,1.65cqmin,12px);letter-spacing:.2em;font-weight:700;color:#8fb3a4;white-space:nowrap}
.pk-street:empty{display:none}
.pk-boardrow{display:flex;gap:.85cqmin;justify-content:center;align-items:flex-end;
  filter:drop-shadow(0 8px 16px rgba(0,0,0,.5))}
.pk-boardrow .pk-card:nth-child(1){transform:rotate(-2.4deg) translateY(1px)}
.pk-boardrow .pk-card:nth-child(2){transform:rotate(-1.1deg)}
.pk-boardrow .pk-card:nth-child(4){transform:rotate(1.1deg)}
.pk-boardrow .pk-card:nth-child(5){transform:rotate(2.4deg) translateY(1px)}
.pk-boardrow:empty{display:none}
.pk-pot{display:inline-flex;align-items:center;gap:.65cqmin;padding:.42cqmin 1.3cqmin;border-radius:99px;
  white-space:nowrap;font-size:clamp(10px,1.95cqmin,13px);font-weight:750;color:var(--cream,#f2e0b4);
  font-variant-numeric:tabular-nums;
  background:rgba(8,15,13,.82);border:1px solid rgba(232,197,122,.36);
  box-shadow:0 8px 20px rgba(0,0,0,.36),inset 0 1px 0 rgba(255,255,255,.06)}
.pk-pot::before{content:"";width:1.25cqmin;height:1.25cqmin;border-radius:50%;
  background:radial-gradient(circle at 35% 30%,#ffe8a3,#d9b25a 55%,#8a6a24);
  box-shadow:inset 0 0 0 .2cqmin rgba(255,255,255,.42)}
.pk-pot:empty{display:none}
.pk-result{display:inline-flex;align-items:center;gap:.55cqmin;white-space:nowrap;max-width:100%;overflow:hidden;
  text-overflow:ellipsis;padding:.45cqmin 1.5cqmin;border-radius:99px;
  font-size:clamp(10px,1.95cqmin,13px);font-weight:700;color:#c9f5dc;
  background:rgba(7,16,13,.94);
  border:1px solid rgba(110,231,168,.55);
  box-shadow:0 8px 20px rgba(0,0,0,.35),0 0 22px rgba(110,231,168,.16);animation:pk-pop .32s ease-out}
.pk-result:empty{display:none}
@keyframes pk-pop{from{opacity:0;transform:translateY(4px) scale(.96)}}

/* 座位牌板：宽度上限 + 贴边不越界 + 逐级 min-width:0 省略 */
.pk-seat{position:absolute;transform:translate(-50%,-50%);display:flex;flex-direction:column;align-items:center;
  gap:1.5cqmin;width:max-content;max-width:min(30cqmin,264px);transition:opacity .25s ease,filter .25s ease}
.pk-plate-wrap{position:relative;max-width:100%}
.pk-plate{display:flex;align-items:center;gap:.95cqmin;max-width:100%;
  padding:.65cqmin 1.35cqmin .65cqmin .65cqmin;border-radius:2.4cqmin;
  background:linear-gradient(180deg,rgba(15,25,23,.93),rgba(7,13,12,.95));
  border:1px solid rgba(232,197,122,.22);
  box-shadow:0 10px 24px rgba(0,0,0,.46),inset 0 1px 0 rgba(255,255,255,.06)}
.pk-av{flex:0 0 auto;width:clamp(24px,5.2cqmin,44px);aspect-ratio:1;border-radius:50%;display:grid;place-items:center;
  font-size:clamp(11px,2.3cqmin,18px);font-weight:800;letter-spacing:-.03em;line-height:1;color:#07120e;
  background:radial-gradient(circle at 32% 26%,hsl(var(--h,160) 72% 78%),hsl(var(--h,160) 58% 52%) 58%,hsl(var(--h,160) 52% 36%));
  box-shadow:0 0 0 1px rgba(255,255,255,.26),0 4px 12px rgba(0,0,0,.35)}
.pk-av.pk-av-2{font-size:clamp(9.5px,1.85cqmin,14px);letter-spacing:-.05em}
.pk-pinfo{display:flex;flex-direction:column;gap:.22cqmin;min-width:0;flex:1 1 auto;align-items:flex-start}
.pk-name{display:flex;align-items:baseline;gap:.45cqmin;min-width:0;max-width:100%;white-space:nowrap;overflow:hidden;
  font-size:clamp(11px,2.3cqmin,15px);line-height:1.18;font-weight:700;color:#f5f1e6}
.pk-nm{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}
.pk-model{flex:0 2 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;font-size:.76em;font-weight:500;color:#93aca0}
.pk-line{display:flex;align-items:center;gap:.5cqmin;max-width:100%;white-space:nowrap;overflow:hidden;
  font-size:clamp(9px,1.85cqmin,12px);font-weight:600;color:#9bb8a9;font-variant-numeric:tabular-nums;line-height:1.1}
.pk-stack{color:#dcefe2;font-weight:750}
.pk-delta{color:#6ee7a8;font-weight:750}
.pk-badge{display:inline-flex;align-items:center;padding:.16cqmin .65cqmin;border-radius:99px;font-size:.86em;
  font-weight:700;letter-spacing:.02em}
.pk-badge.pk-allin{color:#ffc46b;background:rgba(255,170,60,.13);border:1px solid rgba(255,170,60,.42)}
.pk-badge.pk-fold{color:#8f8579;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1)}
.pk-flag{position:absolute;left:50%;top:0;transform:translate(-50%,-58%);white-space:nowrap;pointer-events:none;z-index:2;
  padding:.2cqmin .85cqmin;border-radius:99px;font-size:clamp(8px,1.5cqmin,10px);font-weight:800;letter-spacing:.05em}
.pk-flag.pk-turn{background:linear-gradient(180deg,#f4d795,#d9b25a);color:#1b1408;box-shadow:0 4px 12px rgba(0,0,0,.4)}
.pk-flag.pk-win{background:linear-gradient(180deg,#93f0bf,#3fbf7d);color:#06130d;box-shadow:0 4px 12px rgba(0,0,0,.4)}
.pk-btn{position:absolute;right:-.9cqmin;top:-.9cqmin;width:clamp(16px,3cqmin,26px);aspect-ratio:1;border-radius:50%;
  display:grid;place-items:center;font-size:clamp(7px,1.45cqmin,10px);font-weight:800;color:#3c2c0d;z-index:2;
  background:linear-gradient(180deg,#fffaea,#edd79c 55%,#c9a94f);
  box-shadow:0 0 0 1px rgba(255,255,255,.5),0 0 0 2px rgba(216,180,90,.55),0 4px 10px rgba(0,0,0,.5)}
.pk-seat.pk-turn .pk-plate{border-color:rgba(232,197,122,.85);
  box-shadow:0 0 0 1px rgba(232,197,122,.32),0 0 28px rgba(232,197,122,.20),0 10px 24px rgba(0,0,0,.5)}
.pk-seat.pk-turn .pk-av{box-shadow:0 0 0 2px #0b1311,0 0 0 4px rgba(232,197,122,.85),0 0 16px rgba(232,197,122,.4)}
.pk-seat.pk-win .pk-plate{border-color:rgba(110,231,168,.78);
  box-shadow:0 0 0 1px rgba(110,231,168,.3),0 0 30px rgba(110,231,168,.2),0 10px 24px rgba(0,0,0,.5)}
.pk-seat.pk-fold{opacity:.48;filter:saturate(.3)}
.pk-seat.pk-fold .pk-av{box-shadow:0 0 0 1px rgba(255,255,255,.12)}

/* 牌 */
.pk-cards{display:flex;gap:.55cqmin;align-items:flex-end;filter:drop-shadow(0 6px 12px rgba(0,0,0,.45))}
.pk-card{position:relative;flex:0 0 auto;overflow:hidden;line-height:1;color:#131c22;
  background:linear-gradient(168deg,#ffffff 0%,#f6f8f5 58%,#e6eae6 100%);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.95),0 0 0 1px rgba(0,0,0,.28),0 3px 8px rgba(0,0,0,.42)}
.pk-card::after{content:"";position:absolute;inset:1.5px;border-radius:inherit;border:1px solid rgba(0,0,0,.05);pointer-events:none}
.pk-card .pk-r{position:absolute;left:.36em;top:.34em;font-weight:800;font-size:1.2em;letter-spacing:-.02em}
.pk-card .pk-s{position:absolute;left:.46em;top:1.52em;font-size:.86em;line-height:1;opacity:.92}
.pk-card .pk-b{position:absolute;right:.14em;bottom:.06em;font-size:1.9em;line-height:1;opacity:.20}
.pk-card.pk-red{color:#c9253b}
.pk-card.pk-board{width:6.9cqmin;height:9.7cqmin;font-size:2.1cqmin;border-radius:1.05cqmin}
.pk-card.pk-seat-card{width:4.5cqmin;height:6.35cqmin;border-radius:.9cqmin;font-size:clamp(9px,1.72cqmin,13px)}
.pk-card.pk-back{color:transparent;
  background:
    repeating-linear-gradient(45deg,rgba(170,205,255,.10) 0 2px,transparent 2px 6px),
    repeating-linear-gradient(-45deg,rgba(170,205,255,.07) 0 2px,transparent 2px 6px),
    linear-gradient(160deg,#17396b 0%,#0c2144 55%,#0a1a34 100%);
  box-shadow:inset 0 0 0 1.5px #091222,inset 0 0 0 2.5px rgba(232,197,122,.34),0 0 0 1px rgba(0,0,0,.4),0 3px 8px rgba(0,0,0,.42)}
.pk-card.pk-back::after{display:none}

.pk-bet{position:absolute;transform:translate(-50%,-50%);display:flex;align-items:center;gap:.5cqmin;white-space:nowrap;
  padding:.32cqmin 1.05cqmin .32cqmin .78cqmin;border-radius:99px;font-weight:750;font-variant-numeric:tabular-nums;
  font-size:clamp(9px,1.78cqmin,12px);color:#f3e3bd;background:rgba(8,14,12,.92);border:1px solid rgba(232,197,122,.28);
  box-shadow:0 6px 14px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.05)}
.pk-bet::before{content:"";width:1.35cqmin;height:1.35cqmin;border-radius:50%;
  background:radial-gradient(circle at 35% 30%,#ff9a7a,#cf3a4e 58%,#7d1626);
  box-shadow:inset 0 0 0 .25cqmin rgba(255,255,255,.45),0 0 0 1px rgba(0,0,0,.5)}

.pk-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:1.6cqmin;
  font-size:clamp(9px,2.3cqmin,13px);color:#a9c9b8;letter-spacing:.1em}
.pk-wait::before{content:"";width:2cqmin;height:2cqmin;border-radius:50%;
  border:2px solid rgba(216,180,90,.25);border-top-color:rgba(244,231,195,.9);
  animation:pk-spin 1.1s linear infinite}
@keyframes pk-spin{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){.pk-result,.pk-wait::before{animation:none}}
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
  const glyph = SUIT_GLYPH[suit] || ''
  return (
    '<div class="pk-card ' + (size === 'board' ? 'pk-board' : 'pk-seat-card') + red + '">' +
    '<span class="pk-r">' + label + '</span>' +
    '<span class="pk-s">' + glyph + '</span>' +
    '<span class="pk-b">' + glyph + '</span></div>'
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
  const base = parseHex(boardHex, { r: 14, g: 61, b: 53 })
  const gold = parseHex(primaryHex, { r: 232, g: 197, b: 122 })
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
        // 百分比坐标相对 .pk-seats（= 毡面同框）：座位环半径 34/36，留出牌板安全区；下注靠内一圈
        const cx = 50 + 34 * Math.cos(rad)
        const cy = 50 + 36 * Math.sin(rad)
        const bx = 50 + 34 * 0.55 * Math.cos(rad)
        const by = 50 + 36 * 0.55 * Math.sin(rad)
        const ident = seatIdentity(names[s.seat], s.seat)
        const name = ident.full
        const av = avatarText(ident.main)
        const turn = pk.toAct != null && pk.toAct === s.seat
        const isWin = winners.has(s.seat)
        const delta = deltaOf(s.seat)
        const cls = ['pk-seat']
        if (turn) cls.push('pk-turn')
        if (s.folded) cls.push('pk-fold')
        if (isWin) cls.push('pk-win')

        const cards = (s.cards || []).slice(0, 2)
        const cardHtml = cards.length
          ? cards.map((c) => cardEl(c, 'seat')).join('')
          : s.folded
            ? ''
            : backEl() + backEl()
        const isButton = pk.button === s.seat

        // 牌板第二行：弃牌徽章 / 全下徽章 + 筹码 / 筹码；赢家再加收益
        let lineHtml
        if (s.folded) {
          lineHtml = '<span class="pk-badge pk-fold">弃牌</span>'
        } else if (s.allin) {
          lineHtml = '<span class="pk-badge pk-allin">全下</span><span class="pk-stack">' + s.stack + '</span>'
        } else {
          lineHtml = '<span class="pk-stack">' + s.stack + '</span>'
        }
        if (isWin && delta > 0) lineHtml += '<span class="pk-delta">+' + delta + '</span>'

        const flagHtml = turn
          ? '<span class="pk-flag pk-turn">行动中</span>'
          : isWin && delta > 0
            ? '<span class="pk-flag pk-win">赢 +' + delta + '</span>'
            : ''
        const plate =
          '<div class="pk-plate-wrap">' + flagHtml +
          '<div class="pk-plate">' +
          '<span class="pk-av' + (av.length > 1 ? ' pk-av-2' : '') + '">' + esc(av) + '</span>' +
          '<span class="pk-pinfo">' +
          '<span class="pk-name" title="' + esc(name) + '">' +
          '<span class="pk-nm">' + esc(ident.main) + '</span>' +
          (ident.sub ? '<span class="pk-model">' + esc(ident.sub) + '</span>' : '') + '</span>' +
          '<span class="pk-line">' + lineHtml + '</span>' +
          '</span></div>' +
          (isButton ? '<span class="pk-btn">D</span>' : '') +
          '</div>'
        const cardsBlock = cardHtml ? '<div class="pk-cards">' + cardHtml + '</div>' : ''
        const upper = Math.sin(rad) < 0
        const hue = nameHue(ident.main, (i * 67 + 28) % 360)
        return (
          '<div class="' + cls.join(' ') + '" style="left:' + cx + '%;top:' + cy + '%;--h:' + hue + '">' +
          (upper ? plate + cardsBlock : cardsBlock + plate) +
          '</div>' +
          (s.bet > 0 ? '<div class="pk-bet" style="left:' + bx + '%;top:' + by + '%">' + s.bet + '</div>' : '')
        )
      })
      .join('')

    const resultEl = root.querySelector('.pk-result')
    if (resultEl) {
      const settledWinners = (res && res.winners) || []
      if (res && settledWinners.length > 0 && (pk.pot || 0) === 0) {
        const who = settledWinners.map((w) => seatIdentity(names[w], w).full).join(' / ')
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
        '<div class="pk-surface"><div class="pk-emblem">TEXAS HOLD\'EM</div></div>' +
        '<div class="pk-center">' +
        '<div class="pk-street"></div>' +
        '<div class="pk-boardrow"></div>' +
        '<div class="pk-pot"></div>' +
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