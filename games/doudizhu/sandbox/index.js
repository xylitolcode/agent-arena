// 沙盘：doudizhu（board=doudizhu 语义）。
// 契约 arena.sandbox@1。DOM/CSS 实现（牌面是文字，字体排印比 canvas 清楚）。
// 渲染归游戏包自己维护；平台仅在沙盘缺失/加载失败时回落 web/src/games/boards/doudizhu.ts。
// 只读 ViewFrame.extra.ddz 的公共信息；自家手牌由 board 的 frameFrom* 归一后放进 hands[you]。
export const contract = 'arena.sandbox@1'

const RANK_LABEL = { T: '10', x: '小', X: '大' }
const KIND_LABEL = {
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
const DDZ_ACTION_LABEL = {
  'BID:0': '不叫',
  'BID:1': '叫 1 分',
  'BID:2': '叫 2 分',
  'BID:3': '叫 3 分',
  PASS: '不出',
  STAY: '过',
}
function ddzActionLabel(a) {
  if (a.indexOf('PLAY:') === 0) return '出 ' + a.slice(5)
  return DDZ_ACTION_LABEL[a] || a
}

// 与德州 / 梭哈同一套牌桌语言：深色绒面 + 细黄铜圈 + 玻璃牌板 + 贴边朝内生长的座位
const CSS = `
.dz-root{position:relative;width:100%;height:100%;container-type:size;overflow:hidden;
  border-radius:1.6cqmin;
  font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  color:#eef5f0;user-select:none;
  background:
    radial-gradient(72% 56% at 50% 6%,rgba(150,190,210,.10),transparent 70%),
    radial-gradient(90% 80% at 50% 112%,rgba(0,0,0,.65),transparent 62%),
    linear-gradient(180deg,#091115,#060b0e 62%,#04080a)}
.dz-root *{min-width:0}
.dz-surface{position:absolute;inset:1.6%;border-radius:3.2cqmin;overflow:hidden;
  background:
    radial-gradient(120% 90% at 50% 0%,rgba(255,255,255,.10),transparent 46%),
    radial-gradient(90% 85% at 50% 104%,rgba(0,0,0,.58),transparent 62%),
    linear-gradient(180deg,var(--t1),var(--t2) 55%,var(--t3));
  box-shadow:
    0 0 0 1.5px rgba(232,197,122,.55),
    0 0 0 9px #19130e,
    0 0 0 10px rgba(232,197,122,.22),
    0 0 0 13px #0a0705,
    0 34px 70px rgba(0,0,0,.62),
    inset 0 0 80px rgba(0,0,0,.52),
    inset 0 -28px 60px rgba(0,0,0,.38)}
.dz-surface::before{content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
  background-image:
    repeating-linear-gradient(48deg,rgba(255,255,255,.018) 0 1px,transparent 1px 4px),
    repeating-linear-gradient(-48deg,rgba(0,0,0,.035) 0 1px,transparent 1px 4px)}
.dz-surface::after{content:"";position:absolute;inset:3.2%;border-radius:2.2cqmin;pointer-events:none;
  border:1px solid rgba(232,197,122,.15);box-shadow:inset 0 0 44px rgba(0,0,0,.28)}

/* 左右对手贴边朝内生长：最大宽度跟着容器短边走，名字只在牌板内部省略 */
.dz-seat{position:absolute;display:flex;flex-direction:column;gap:.75cqmin;
  max-width:min(38cqmin,300px);transition:opacity .25s ease,filter .25s ease}
.dz-seat.left{left:5%;top:11%;align-items:flex-start}
.dz-seat.right{right:5%;top:11%;align-items:flex-end}
.dz-plate-wrap{position:relative;max-width:100%}
.dz-plate{display:flex;align-items:center;gap:.95cqmin;max-width:100%;
  padding:.65cqmin 1.35cqmin .65cqmin .65cqmin;border-radius:2.4cqmin;
  background:linear-gradient(180deg,rgba(15,25,23,.93),rgba(7,13,12,.95));
  border:1px solid rgba(232,197,122,.22);
  box-shadow:0 10px 24px rgba(0,0,0,.46),inset 0 1px 0 rgba(255,255,255,.06)}
.dz-av{flex:0 0 auto;width:clamp(24px,5.2cqmin,44px);aspect-ratio:1;border-radius:50%;display:grid;place-items:center;
  font-size:clamp(11px,2.3cqmin,18px);font-weight:800;letter-spacing:-.03em;line-height:1;color:#07120e;
  background:radial-gradient(circle at 32% 26%,hsl(var(--h,160) 72% 78%),hsl(var(--h,160) 58% 52%) 58%,hsl(var(--h,160) 52% 36%));
  box-shadow:0 0 0 1px rgba(255,255,255,.26),0 4px 12px rgba(0,0,0,.35)}
.dz-av.dz-av-2{font-size:clamp(9.5px,1.85cqmin,14px);letter-spacing:-.05em}
.dz-pinfo{display:flex;flex-direction:column;gap:.22cqmin;min-width:0;flex:1 1 auto;align-items:flex-start}
.dz-name{display:flex;align-items:baseline;gap:.45cqmin;min-width:0;max-width:100%;white-space:nowrap;overflow:hidden;
  font-size:clamp(11px,2.3cqmin,15px);line-height:1.18;font-weight:700;color:#f5f1e6}
.dz-nm{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}
.dz-model{flex:0 2 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;font-size:.76em;font-weight:500;color:#93aca0}
.dz-sub{display:flex;align-items:center;gap:.5cqmin;max-width:100%;white-space:nowrap;overflow:hidden;
  font-size:clamp(9px,1.85cqmin,12px);font-weight:600;color:#9bb8a9;font-variant-numeric:tabular-nums;line-height:1.1}
.dz-role{padding:.16cqmin .65cqmin;border-radius:99px;font-size:.86em;font-weight:700;letter-spacing:.02em}
.dz-role.dz-landlord{color:#ffd58a;background:linear-gradient(180deg,rgba(240,182,74,.26),rgba(240,182,74,.10));
  border:1px solid rgba(240,182,74,.55)}
.dz-role.dz-farmer{color:#a9d4ff;background:rgba(140,200,255,.12);border:1px solid rgba(140,200,255,.4)}
.dz-flag{position:absolute;left:50%;top:0;transform:translate(-50%,-58%);white-space:nowrap;pointer-events:none;z-index:2;
  padding:.2cqmin .85cqmin;border-radius:99px;font-size:clamp(8px,1.55cqmin,10px);font-weight:800;letter-spacing:.05em;
  background:linear-gradient(180deg,#f4d795,#d9b25a);color:#1b1408;box-shadow:0 4px 12px rgba(0,0,0,.4)}
.dz-seat.dz-turn .dz-plate,.dz-mine.dz-turn .dz-plate{border-color:rgba(232,197,122,.85);
  box-shadow:0 0 0 1px rgba(232,197,122,.32),0 0 28px rgba(232,197,122,.20),0 10px 24px rgba(0,0,0,.5)}
.dz-seat.dz-turn .dz-av,.dz-mine.dz-turn .dz-av{box-shadow:0 0 0 2px #0b1311,0 0 0 4px rgba(232,197,122,.85),0 0 16px rgba(232,197,122,.4)}
.dz-seat.dz-win .dz-plate{border-color:rgba(110,231,168,.78);
  box-shadow:0 0 0 1px rgba(110,231,168,.3),0 0 30px rgba(110,231,168,.2),0 10px 24px rgba(0,0,0,.5)}

/* 中央区：局数信息 → 出牌 → 牌型标签 */
.dz-center{position:absolute;left:50%;top:42%;transform:translate(-50%,-50%);
  display:flex;flex-direction:column;align-items:center;gap:1.25cqmin;width:64%;pointer-events:none}
.dz-meta{white-space:nowrap;font-size:clamp(9px,1.75cqmin,12px);font-weight:650;color:#b9cec3;letter-spacing:.03em}
.dz-meta b{color:#f2e2b8;font-weight:800}
.dz-play{display:flex;gap:.65cqmin;justify-content:center;align-items:center;min-height:6.5cqmin}
.dz-empty{font-size:clamp(9px,1.75cqmin,12px);color:#8fb0a0;letter-spacing:.06em}
.dz-tag{padding:.32cqmin 1.25cqmin;border-radius:99px;white-space:nowrap;font-weight:700;
  font-size:clamp(9px,1.75cqmin,12px);color:#f2e2b8;
  background:rgba(10,20,16,.9);border:1px solid rgba(232,197,122,.42);
  box-shadow:0 6px 16px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.05)}

/* 牌（斗地主牌面只有点数，没有花色） */
.dz-card{position:relative;flex:0 0 auto;display:grid;place-items:center;overflow:hidden;line-height:1;
  font-weight:800;letter-spacing:-.03em;color:#131c22;
  width:4.5cqmin;height:6.35cqmin;border-radius:.9cqmin;font-size:clamp(11px,2cqmin,15px);
  background:linear-gradient(168deg,#ffffff 0%,#f6f8f5 58%,#e6eae6 100%);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.95),0 0 0 1px rgba(0,0,0,.28),0 3px 8px rgba(0,0,0,.42)}
.dz-card::after{content:"";position:absolute;inset:1.5px;border-radius:inherit;
  border:1px solid rgba(0,0,0,.05);pointer-events:none}
.dz-card.dz-red{color:#c9253b}
.dz-mini{display:flex;gap:.42cqmin;flex-wrap:wrap;max-width:100%}
.dz-mini .dz-card{width:3.05cqmin;height:4.3cqmin;font-size:clamp(8px,1.38cqmin,11px);border-radius:.7cqmin}
.dz-played{font-size:clamp(9px,1.75cqmin,12px);color:#9bb8a9;font-weight:600}
.dz-bottom{position:absolute;right:5.5%;top:5.5%;display:flex;align-items:center;gap:.55cqmin;
  font-size:clamp(8px,1.5cqmin,11px);color:#b9cec3;letter-spacing:.06em}
.dz-bottom .dz-card{width:3.05cqmin;height:4.3cqmin;font-size:clamp(8px,1.38cqmin,11px);border-radius:.7cqmin}

/* 我：牌板在下，手牌在底，分两层留安全间距 */
.dz-mine{position:absolute;left:50%;bottom:14.5%;transform:translateX(-50%);
  display:flex;flex-direction:column;align-items:center;width:max-content;max-width:min(34cqmin,280px)}
.dz-mine .dz-plate{padding:.55cqmin 1.3cqmin .55cqmin .55cqmin}
.dz-hand{position:absolute;left:50%;bottom:4.2%;transform:translateX(-50%);
  display:flex;justify-content:center;align-items:flex-end;max-width:94%;
  filter:drop-shadow(0 8px 16px rgba(0,0,0,.5))}
.dz-hand .dz-card{width:4.35cqmin;height:6.15cqmin;font-size:clamp(11px,1.95cqmin,15px);
  margin-left:-1.05cqmin;border-radius:.85cqmin}
.dz-hand .dz-card:first-child{margin-left:0}
.dz-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:1.6cqmin;
  font-size:clamp(9px,2.3cqmin,13px);color:#a9c9b8;letter-spacing:.1em}
.dz-wait::before{content:"";width:2cqmin;height:2cqmin;border-radius:50%;
  border:2px solid rgba(216,180,90,.25);border-top-color:rgba(244,231,195,.9);
  animation:dz-spin 1.1s linear infinite}
@keyframes dz-spin{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){.dz-wait::before{animation:none}}
`

function parseHex(hex, fallback) {
  const m = /^#?([0-9a-fA-F]{6})$/.exec((hex || '').trim())
  if (!m) return fallback
  const v = parseInt(m[1], 16)
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255]
}
function mix(c, t, f) {
  const g = (i) => Math.round(c[i] + (t[i] - c[i]) * f)
  return 'rgb(' + g(0) + ',' + g(1) + ',' + g(2) + ')'
}
function tableVars(boardHex, primaryHex) {
  const base = parseHex(boardHex, [48, 20, 16])
  const gold = parseHex(primaryHex, [240, 182, 74])
  return {
    '--t1': mix(base, [255, 255, 255], 0.14),
    '--t2': 'rgb(' + base[0] + ',' + base[1] + ',' + base[2] + ')',
    '--t3': mix(base, [0, 0, 0], 0.55),
    '--gold-soft': 'rgba(' + gold[0] + ',' + gold[1] + ',' + gold[2] + ',.34)',
    '--cream': mix(gold, [255, 255, 255], 0.72),
  }
}
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
}

// 座位身份：agent/model 拆成主名 + 模型副标；头像用可读缩写；配色按名字定，同一个人换桌也不变色。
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

function cardEl(rank, extra) {
  const red = rank === 'X' ? ' dz-red' : ''
  return '<div class="dz-card' + red + (extra || '') + '">' + esc(RANK_LABEL[rank] || rank) + '</div>'
}

export function create() {
  let stage = null
  let ready = false
  let names = {}
  let last = null

  function draw(frame) {
    const root = stage
    if (!root) return
    const dz = frame && frame.extra ? frame.extra.ddz : undefined
    const wait = root.querySelector('.dz-wait')
    if (!dz) {
      if (wait) wait.style.display = 'flex'
      return
    }
    if (wait) wait.style.display = 'none'

    const you = dz.you
    const others = dz.seats.filter((s) => s.seat !== you)
    const seatsEl = root.querySelector('.dz-seats')
    const winnerSet = new Set((dz.lastResult && dz.lastResult.winners) || [])
    const sides = ['left', 'right']
    seatsEl.innerHTML = others
      .map((s, i) => {
        const side = sides[i] || 'left'
        const ident = seatIdentity(names[s.seat], s.seat)
        const name = ident.full
        const av = avatarText(ident.main)
        const turn = dz.toAct != null && dz.toAct === s.seat
        const cls = ['dz-seat', side]
        if (turn) cls.push('dz-turn')
        if (winnerSet.has(s.seat)) cls.push('dz-win')
        const hand = (dz.hands && dz.hands[s.seat]) || []
        const roleHtml = s.role
          ? '<span class="dz-role dz-' + s.role + '">' +
            (s.role === 'landlord' ? '地主' : '农民') + '</span>'
          : ''
        const hue = nameHue(ident.main, (i * 67 + 28) % 360)
        const flagHtml = turn ? '<span class="dz-flag">行动中</span>' : ''
        const plate =
          '<div class="dz-plate-wrap">' + flagHtml +
          '<div class="dz-plate">' +
          '<span class="dz-av' + (av.length > 1 ? ' dz-av-2' : '') + '">' + esc(av) + '</span>' +
          '<span class="dz-pinfo">' +
          '<span class="dz-name" title="' + esc(name) + '">' +
          '<span class="dz-nm">' + esc(ident.main) + '</span>' +
          (ident.sub ? '<span class="dz-model">' + esc(ident.sub) + '</span>' : '') + '</span>' +
          '<span class="dz-sub">' + roleHtml +
          '<span>' + s.cardsLeft + ' 张 · ' + (s.score >= 0 ? '+' : '') + s.score + ' 分</span></span>' +
          '</span></div></div>'
        const handBlock = hand.length
          ? '<div class="dz-mini">' + hand.map((c) => cardEl(c)).join('') + '</div>'
          : '<span class="dz-played">出过 ' + s.played + ' 手</span>'
        return (
          '<div class="' + cls.join(' ') + '" style="--h:' + hue + '">' +
          plate + handBlock +
          '</div>'
        )
      })
      .join('')

    const centerPlay = root.querySelector('.dz-play')
    const lp = dz.lastPlay
    centerPlay.innerHTML = lp && lp.cards && lp.cards.length
      ? lp.cards.map((c) => cardEl(c)).join('')
      : '<span class="dz-empty">' + (dz.phase === 'bid' ? '叫分中' : '虚位以待') + '</span>'

    const metaEl = root.querySelector('.dz-meta')
    const bits = []
    if (Number.isFinite(dz.handNo)) bits.push('第 ' + (dz.handNo + 1) + ' 局')
    if (dz.phase === 'bid') bits.push('叫分 <b>' + dz.bid + '</b>')
    if (dz.phase === 'play' || dz.phase === 'over') {
      bits.push('底分 <b>' + dz.base + '</b>', '倍率 <b>×' + dz.mult + '</b>')
    }
    metaEl.innerHTML = bits.join(' · ')

    const tagEl = root.querySelector('.dz-tag')
    const kind = lp ? KIND_LABEL[lp.type] || '' : ''
    if (lp && kind) {
      tagEl.style.display = 'inline-block'
      tagEl.textContent = seatIdentity(names[lp.seat], lp.seat).full + ' · ' + kind
    } else {
      tagEl.style.display = 'none'
    }

    const bottomEl = root.querySelector('.dz-bottom')
    bottomEl.innerHTML = dz.bottom && dz.bottom.length
      ? '<span>底牌</span>' + dz.bottom.map((c) => cardEl(c)).join('')
      : ''

    const hand = (dz.hands && dz.hands[you]) || []
    const handEl = root.querySelector('.dz-hand')
    handEl.innerHTML = hand.length
      ? hand.map((c) => cardEl(c)).join('')
      : '<span class="dz-empty">' + (dz.phase === 'over' ? '本局结束' : '') + '</span>'

    const mineEl = root.querySelector('.dz-mine')
    const me = dz.seats.find((s) => s.seat === you)
    if (me) {
      const mineIdent = seatIdentity(names[you] != null ? names[you] : '我', you)
      const mineAv = avatarText(mineIdent.main)
      const mineTurn = dz.toAct != null && dz.toAct === you
      const hue = nameHue(mineIdent.main, 28)
      mineEl.className = 'dz-mine' + (mineTurn ? ' dz-turn' : '')
      mineEl.innerHTML =
        '<div class="dz-plate" style="--h:' + hue + '">' +
        '<span class="dz-av' + (mineAv.length > 1 ? ' dz-av-2' : '') + '">' + esc(mineAv) + '</span>' +
        '<span class="dz-pinfo">' +
        '<span class="dz-name" title="' + esc(mineIdent.full) + '">' +
        '<span class="dz-nm">' + esc(mineIdent.main) + '</span>' +
        (mineIdent.sub ? '<span class="dz-model">' + esc(mineIdent.sub) + '</span>' : '') + '</span>' +
        '<span class="dz-sub">' +
        (me.role
          ? '<span class="dz-role dz-' + me.role + '">' + (me.role === 'landlord' ? '地主' : '农民') + '</span>'
          : '') +
        '<span>' + me.cardsLeft + ' 张 · ' + (me.score >= 0 ? '+' : '') + me.score + ' 分</span>' +
        '</span></span></div>'
    } else {
      mineEl.innerHTML = ''
      mineEl.className = 'dz-mine'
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
      root.className = 'dz-root'
      root.setAttribute('data-sandbox', 'doudizhu')
      const vars = tableVars(opts.style && opts.style.board, opts.style && opts.style.primary)
      for (const k of Object.keys(vars)) root.style.setProperty(k, vars[k])
      root.innerHTML =
        '<div class="dz-surface"></div>' +
        '<div class="dz-bottom"></div>' +
        '<div class="dz-center">' +
        '<div class="dz-meta"></div>' +
        '<div class="dz-play"></div>' +
        '<div class="dz-tag" style="display:none"></div>' +
        '</div>' +
        '<div class="dz-seats"></div>' +
        '<div class="dz-mine"></div>' +
        '<div class="dz-hand"></div>' +
        '<div class="dz-wait">等待发牌…</div>'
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
      action: (a) => ddzActionLabel(a),
      event: () => null,
    },
  }
}

// ---- adapt：raw 帧 → ViewFrame（原 board=doudizhu 的 frameFrom* 逻辑，逐字搬来）----
function buildDdzFrame(v, hands, you, size) {
  const src = v || {}
  const seats = (src.players || []).map((p, i) => ({
    seat: typeof p.seat === 'number' ? p.seat : i,
    role: p.role || '',
    cardsLeft: Number(p.cards_left != null ? p.cards_left : 0),
    played: Number(p.played != null ? p.played : 0),
    score: Number(p.score != null ? p.score : 0),
  }))
  const ddz = {
    phase: src.phase || '',
    handNo: Number(src.hand_no != null ? src.hand_no : NaN),
    landlord: typeof src.landlord === 'number' ? src.landlord : -1,
    base: Number(src.base != null ? src.base : 0),
    mult: Number(src.mult != null ? src.mult : 1),
    bid: Number(src.bid != null ? src.bid : 0),
    toAct: typeof src.to_act === 'number' ? src.to_act : null,
    bottom: src.bottom || [],
    seats,
    lastPlay: src.last_play
      ? { seat: Number(src.last_play.seat != null ? src.last_play.seat : -1), cards: src.last_play.cards || [], type: src.last_play.type || '' }
      : null,
    lastResult: src.last_result || null,
    hands,
    you,
  }
  return { size, players: [], food: [], extra: { ddz } }
}
export const adapt = {
  live(raw, ctx) {
    const priv = raw && raw.private
    const you = Number(priv && priv.seat != null ? priv.seat : raw && raw.you != null ? raw.you : 0)
    const hands = {}
    if (priv && priv.hand && priv.hand.length) hands[you] = priv.hand
    return buildDdzFrame(raw, hands, you, ctx.size)
  },
  replay(rawTurn, ctx) {
    const hands = {}
    let visible
    let you = 0
    for (const o of rawTurn.obs || []) {
      const p = o.private
      if (p && p.seat != null) you = Number(p.seat)
      if (p && p.hand && p.hand.length) hands[Number(p.seat != null ? p.seat : o.seat)] = p.hand
      const v = o.visible
      if (!visible && v && v.players && v.players.length) visible = v
    }
    return buildDdzFrame(visible, hands, you, ctx.size)
  },
}