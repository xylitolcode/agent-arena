// 沙盘：two-kingdoms（双王共治 · 双人合作剧情卡牌，类《王权》×《苏丹的游戏》）。
// 契约 arena.sandbox@1。纯 DOM + 单文件内联 CSS，无构建、无外部依赖。
// 只读 ViewFrame.extra['two-kingdoms']；不含任何规则判断，纯展示层。
export const contract = 'arena.sandbox@1'

// ---------------------------------------------------------------------------
// 文案 / 配色表（与 content.py 的可见字段对齐；只做中文标签与配色映射）
// ---------------------------------------------------------------------------

const ROLE_NAMES = ['掌玺大臣', '护国元帅']
const ROLE_SHORT = ['掌玺', '元帅']
const SIDE_KEYS = ['inner', 'outer']
const SIDE_LABELS = ['内务', '外务']

const PHASE_LABEL = {
  start: '晨钟 · 翻牌',
  vote: '廷议 · 亮票',
  play: '御前 · 出牌',
  resolve: '朝会 · 结算',
  over: '终局',
}

// 五轨：颜色 + 危险方向（low=过低要命，high=过高要命）
const TRACKS = [
  { key: '民心', color: '#7cc48a', danger: 'low' },
  { key: '军心', color: '#6f9be8', danger: 'low' },
  { key: '国库', color: '#e6c25a', danger: 'low' },
  { key: '圣眷', color: '#c9b8ff', danger: 'high' },
  { key: '王意', color: '#e0706b', danger: 'high' },
]

// 某轨 +1 对玩家是好事还是坏事（只用于给增减数值上色）
const GOOD_SIGN = { 民心: 1, 军心: 1, 国库: 1, 圣眷: -1, 王意: -1 }

const CAT_TONE = {
  血祭: '#c25b4e',
  奢宴: '#d9a24a',
  征伐: '#a35d3a',
  虚荣: '#b07bb8',
  秘仪: '#5f9ea0',
  '—': '#8a8070',
}

// [背景上, 背景下, 字色, 描边]
const CARD_TONE = {
  金币: ['#3b3013', '#221a08', '#f6dd94', 'rgba(230,194,90,.65)'],
  粮草: ['#33370f', '#1c1f08', '#e6e28a', 'rgba(201,194,90,.6)'],
  工匠: ['#3a2a17', '#20150b', '#ecc79c', 'rgba(214,160,102,.6)'],
  人情: ['#3d1c24', '#240f14', '#f2aab6', 'rgba(217,117,136,.6)'],
  药草: ['#173623', '#0c2014', '#a6e3ac', 'rgba(95,191,113,.6)'],
  兵员: ['#1d2b40', '#101927', '#b9d1f0', 'rgba(111,155,232,.65)'],
  密探: ['#2a2144', '#17112b', '#cdb8f2', 'rgba(169,138,232,.65)'],
  军粮: ['#34341a', '#1d1d0d', '#d9d38a', 'rgba(191,180,95,.6)'],
  佣兵: ['#40230f', '#261307', '#f2b48a', 'rgba(217,138,85,.65)'],
  使节: ['#12393a', '#0a2122', '#a0e6e0', 'rgba(82,194,188,.65)'],
  囚犯: ['#2c2c2c', '#191919', '#c4c4c4', 'rgba(154,154,154,.6)'],
}
const CARD_FALLBACK = ['#2e2a22', '#1a1712', '#e6dcc4', 'rgba(143,128,98,.6)']

// 结局图鉴（沙盘自带文案副本，仅用于终局横幅；与 content.ENDINGS 保持一致）
const ENDINGS = {
  pendulum_stop: {
    title: '钟摆停摆', win: true, kind: 'final',
    text: '先王密诏摊在桌上——埃德里克从没疯过。教廷用圣债勒着王国，他只能装疯，用一张张荒诞王命逼出谁值得托付。钟摆停了。从今往后，白塔城的钟只敲整点。',
  },
  dual_regency: {
    title: '双摄政', win: true, kind: 'final',
    text: '国王离不开你们了。新诏书盖了双印：摄政之位，永续。百姓说王国有两个太阳——就是不知道第三个会不会被晒死。',
  },
  loyal_end: {
    title: '忠臣善终', win: true, kind: 'final',
    text: '债清了，钟楼也修完了。钟摆王在加冕周年那天给了你们一人一座庄园、一个封号、一句“辛苦了”。这是林登王国最好的结局——至少史书这么写。',
  },
  raven: {
    title: '渡鸦号', win: true, kind: 'instant',
    text: '月黑风高，两个人在码头汇合，包袱里是这些年从账上“合理损耗”出来的金币。渡鸦号起锚。身后白塔城的灯还亮着——那是别人的麻烦了。',
  },
  gallows: {
    title: '绞架与乌鸦', win: false, kind: 'instant',
    text: '钟摆王说，办不到王命的人留着也没用。两根绳子，一高一低，据说是按身高差来的。',
  },
  people_bell: {
    title: '人民的钟声', win: false, kind: 'instant',
    text: '先来的是面包店老板，然后是铁匠，最后是整条街。白塔城的钟被他们敲响了，这回是丧钟。',
  },
  swords_council: {
    title: '刀剑的议会', win: false, kind: 'instant',
    text: '边军开进白塔城那天，没人抵抗。佣兵团长把一张纸条拍在王座扶手上：“要么加饷，要么换人。”——纸是空白的，意思都懂。',
  },
  empty_treasury: {
    title: '空国库', win: false, kind: 'instant',
    text: '王室金库只剩一只蜘蛛。威尼斯来的债主搬走了王冠上的宝石，拿去抵利息。林登王国从此改叫“那个还不起钱的王国”。',
  },
  white_crown: {
    title: '圣白之冠', win: false, kind: 'instant',
    text: '教宗的特使在城门口宣读了诏书：林登王国，自即日起为圣座的“永久教产”。白塔尖顶挂上了白旗——白色倒是跟教会很配。',
  },
}

// ---------------------------------------------------------------------------
// 小工具
// ---------------------------------------------------------------------------

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ))
}

function num(v, d) {
  const n = Number(v)
  return Number.isFinite(n) ? n : d
}

function fmtDelta(n) {
  const v = Math.round(Number(n) || 0)
  if (v > 0) return '+' + v
  if (v < 0) return '−' + Math.abs(v)
  return '±0'
}

const SIGN_COLOR = { good: '#1f6b3a', bad: '#9a3324', flat: '#6b5c42' }

function deltaColor(key, v) {
  if (!v) return SIGN_COLOR.flat
  const good = (Number(GOOD_SIGN[key]) || 1) * v > 0
  return good ? SIGN_COLOR.good : SIGN_COLOR.bad
}

/** 数值增减小签：民心+2 / 王意−1（按好坏上墨色） */
function deltaChip(key, v, onParchment) {
  const n = Math.round(Number(v) || 0)
  if (!n) return ''
  const col = deltaColor(key, n)
  const st = onParchment ? 'color:' + col + ';font-weight:700' : 'color:' + col
  return '<span class="tk-delta" style="' + st + '">' + esc(key) + fmtDelta(n) + '</span>'
}

/** 王命奖励（喂饱后的效果）：reward 是 {轨道: 增减} */
function rewardHtml(reward) {
  const rw = reward && typeof reward === 'object' ? reward : {}
  const keys = Object.keys(rw)
  if (!keys.length) return '<span class="tk-muted">无额外赏罚</span>'
  return keys.map((k) => deltaChip(k, rw[k], true)).join('<span class="tk-sep">·</span>')
}

function actionLabel(raw) {
  if (typeof raw !== 'string') return String(raw == null ? '' : raw)
  const s = raw.trim()
  if (s === 'END') return '收手（本朝不再出牌）'
  if (s === 'STAY') return '候场'
  const m = (re) => s.match(re)
  let x
  if ((x = m(/^VOTE:([a-z])$/i))) return '廷议投「' + x[1].toUpperCase() + '」'
  if ((x = m(/^PLAY:([^:]+):(.+)$/))) return '出牌 ' + x[1] + ' → 王命 ' + x[2]
  if ((x = m(/^FOLD:([^:]+):(.+)$/))) return '折算 ' + x[1].replace(',', '+') + ' → 王命 ' + x[2]
  if ((x = m(/^CHAR:([^:]+):(.+)$/))) return '人物牌 ' + x[1] + ' → 王命 ' + x[2]
  if ((x = m(/^PAY:(.+)$/))) return '还债 ' + x[1]
  return s
}

function trackTone(track, v) {
  if (track.danger === 'high') {
    if (v >= 9) return 'crit'
    if (v >= 7) return 'warn'
    return 'ok'
  }
  if (v <= 1) return 'crit'
  if (v <= 2) return 'warn'
  return 'ok'
}

const TONE_COLOR = { ok: null, warn: '#f0a04a', crit: '#ff6b5e' }

// ---------------------------------------------------------------------------
// CSS
// ---------------------------------------------------------------------------

const CSS = `
.tk-root{position:relative;width:100%;height:100%;container-type:size;container-name:tk;overflow:hidden;
  color:#ece3cf;font-size:13px;line-height:1.45;user-select:none;-webkit-font-smoothing:antialiased;
  font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  background:#120e0a;--gold:#c9a227;--paper:#f6dd94}
.tk-root *{box-sizing:border-box;min-width:0}
.tk-bg{position:absolute;inset:0;pointer-events:none;
  background:
    radial-gradient(80% 55% at 50% -8%,rgba(201,162,39,.16),transparent 62%),
    radial-gradient(60% 50% at 8% 108%,rgba(90,60,30,.5),transparent 60%),
    radial-gradient(60% 50% at 96% 104%,rgba(44,32,66,.42),transparent 60%),
    repeating-linear-gradient(0deg,rgba(255,240,210,.018) 0 1px,transparent 1px 3px),
    linear-gradient(180deg,#19130d,#0e0a07 70%,#0a0705)}
.tk-scroll{position:absolute;inset:0;overflow:auto;scrollbar-width:thin;scrollbar-color:rgba(201,162,39,.35) transparent}
.tk-inner{position:relative;display:flex;flex-direction:column;gap:9px;padding:11px 13px 13px;min-height:100%}

/* 顶栏 */
.tk-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.tk-brand{display:flex;align-items:center;gap:9px}
.tk-crest{display:grid;place-items:center;width:34px;height:34px;border-radius:8px;flex:none;color:#f0d27a;
  background:linear-gradient(160deg,#3a2c12,#20170a);border:1px solid rgba(230,194,90,.55);
  box-shadow:inset 0 0 10px rgba(0,0,0,.5),0 2px 8px rgba(0,0,0,.4)}
.tk-name{font-family:"Noto Serif SC","Songti SC","STSong","SimSun",Georgia,serif;font-weight:700;font-size:18px;
  letter-spacing:.1em;color:#f6e2a8;line-height:1.15}
.tk-sub{font-size:10.5px;color:#9c8f78;letter-spacing:.18em}
.tk-meta{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.tk-chip{display:inline-flex;align-items:center;gap:3px;padding:3px 9px;border-radius:999px;font-size:12px;white-space:nowrap;
  background:rgba(255,244,220,.05);border:1px solid rgba(201,162,39,.24);color:#cfc3a6}
.tk-chip b{color:#f6dd94;font-family:Georgia,serif;font-size:13px}
.tk-phase-vote{background:rgba(230,194,90,.16);border-color:rgba(230,194,90,.6);color:#f6dd94}
.tk-phase-play.s0{background:rgba(111,155,232,.18);border-color:rgba(111,155,232,.6);color:#c9dcff}
.tk-phase-play.s1{background:rgba(217,105,95,.18);border-color:rgba(217,105,95,.6);color:#ffd0ca}
.tk-phase-play{background:rgba(230,194,90,.12);border-color:rgba(230,194,90,.45);color:#f0dfae}
.tk-phase-start,.tk-phase-resolve{background:rgba(255,244,220,.06);border-color:rgba(255,244,220,.18);color:#c9bda0}
.tk-phase-over{background:rgba(230,194,90,.2);border-color:rgba(230,194,90,.7);color:#fbe6a4}

/* 五轨 + 圣债 */
.tk-tracks{display:grid;grid-template-columns:repeat(5,minmax(0,1fr)) minmax(120px,auto);gap:6px}
.tk-track{display:flex;flex-direction:column;gap:5px;padding:6px 8px 7px;border-radius:9px;
  border:1px solid rgba(201,162,39,.16);background:linear-gradient(180deg,rgba(255,244,220,.055),rgba(255,244,220,.018))}
.tk-track-top{display:flex;justify-content:space-between;align-items:baseline;gap:4px}
.tk-track-name{font-size:11px;letter-spacing:.1em;color:#b9ab8c}
.tk-track-val{font-family:Georgia,serif;font-weight:700;font-size:15px;line-height:1;color:var(--c)}
.tk-track-val i{font-style:normal;font-size:9.5px;color:#7c705c;font-weight:400;margin-left:1px}
.tk-pips{display:grid;grid-template-columns:repeat(10,1fr);gap:2px}
.tk-pip{height:5px;border-radius:1px;background:rgba(255,255,255,.075)}
.tk-pip.on{background:var(--c);box-shadow:0 0 4px var(--c)}
.tk-track.warn{border-color:rgba(240,160,74,.45)}
.tk-track.crit{border-color:rgba(255,107,94,.7);box-shadow:0 0 12px rgba(255,107,94,.18),inset 0 0 12px rgba(255,107,94,.10)}
.tk-track.crit .tk-track-name{color:#ffb1a8}
.tk-debt{display:flex;flex-direction:column;justify-content:space-between;gap:5px;padding:6px 10px 7px;border-radius:9px;
  border:1px solid rgba(201,162,39,.22);background:linear-gradient(180deg,rgba(201,162,39,.11),rgba(255,244,220,.02))}
.tk-debt.ok{border-color:rgba(201,162,39,.22)}
.tk-debt .tk-track-top{width:100%}
.tk-debt-bar{height:6px;border-radius:3px;background:rgba(0,0,0,.45);overflow:hidden;box-shadow:inset 0 0 0 1px rgba(255,255,255,.05)}
.tk-debt-fill{height:100%;border-radius:3px;background:linear-gradient(90deg,#8a6a1e,#e6c25a)}
.tk-debt-hint{font-size:10px;color:#8d8169;letter-spacing:.02em}

/* 主区 */
.tk-main{display:grid;grid-template-columns:minmax(0,1.08fr) minmax(0,1fr);gap:9px;align-items:start}
.tk-col{display:flex;flex-direction:column;gap:9px;min-width:0}
.tk-panel{display:flex;flex-direction:column;gap:7px;padding:8px 10px 10px;border-radius:11px;
  border:1px solid rgba(201,162,39,.2);background:linear-gradient(180deg,rgba(30,23,15,.88),rgba(19,14,10,.9));
  box-shadow:0 6px 16px rgba(0,0,0,.28)}
.tk-sec{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.tk-sec-title{display:flex;align-items:center;gap:6px;font-size:11px;letter-spacing:.22em;color:#c2a45f;font-weight:700}
.tk-sec-title::before{content:"";width:14px;height:1px;background:rgba(201,162,39,.65)}
.tk-hint{font-size:10.5px;color:#8a7d66;letter-spacing:.02em}
.tk-muted{color:#8a7d66}

/* 王命卡（羊皮纸） */
.tk-edicts{display:flex;flex-direction:column;gap:8px}
.tk-edict{position:relative;display:flex;flex-direction:column;gap:5px;padding:8px 11px 9px;border-radius:9px;
  color:#2a2118;border:1px solid #b99e63;
  background:
    radial-gradient(120% 90% at 100% 0%,rgba(140,105,50,.22),transparent 55%),
    linear-gradient(180deg,#efe3c6,#e2d1ab);
  box-shadow:0 8px 16px rgba(0,0,0,.45),inset 0 0 0 1px rgba(255,255,255,.35),inset 0 0 26px rgba(120,85,35,.18)}
.tk-edict.warn{border-color:#c98a3a;box-shadow:0 8px 16px rgba(0,0,0,.45),inset 0 0 0 1px rgba(255,255,255,.35),inset 0 0 26px rgba(180,110,30,.22)}
.tk-edict.crit{border-color:#b0442f;box-shadow:0 0 0 1px rgba(176,68,47,.35),0 8px 16px rgba(0,0,0,.45),inset 0 0 26px rgba(170,50,30,.24)}
.tk-edict-top{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.tk-eid{font-family:Georgia,serif;font-weight:700;font-size:11px;padding:0 5px;border-radius:4px;color:#f3e5c0;background:#3b2c17;letter-spacing:.04em}
.tk-cat{font-size:10.5px;font-weight:700;padding:0 6px;border-radius:4px;color:#fff6e2;letter-spacing:.08em}
.tk-due{margin-left:auto;font-size:11px;font-weight:700;color:#5d4c2d;white-space:nowrap}
.tk-due.warn{color:#8a4c0c;background:rgba(201,138,58,.22);padding:0 6px;border-radius:4px;box-shadow:inset 0 0 0 1px rgba(160,95,25,.45)}
.tk-due.crit{color:#fff1e4;background:#a3281a;padding:0 6px;border-radius:4px;box-shadow:0 1px 0 rgba(0,0,0,.25),0 0 8px rgba(163,40,26,.35)}
.tk-edict-title{font-family:"Noto Serif SC","Songti SC","STSong","SimSun",Georgia,serif;font-weight:700;font-size:15.5px;color:#241708;letter-spacing:.05em;line-height:1.25}
.tk-edict-text{margin:0;font-size:12px;color:#4d3e29;line-height:1.55}
.tk-slotrow{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
.tk-sbadge{flex:none;font-size:10px;font-weight:700;padding:1px 6px;border-radius:4px;letter-spacing:.08em}
.tk-sbadge.inner{background:#2c4a7a;color:#dbe8ff}
.tk-sbadge.outer{background:#7a2c2c;color:#ffe1dc}
.tk-slot{display:inline-flex;align-items:center;gap:3px;padding:1.5px 7px;border-radius:5px;font-size:11.5px;font-weight:600;
  border:1px dashed #8c7a56;color:#6b5c42;background:rgba(255,255,255,.28)}
.tk-slot.filled{border:1px solid #8a6a1e;color:#3a2a08;background:linear-gradient(180deg,#f5dc90,#d9b45a);
  box-shadow:0 1px 3px rgba(90,60,10,.35),inset 0 1px 0 rgba(255,255,255,.5)}
.tk-slot.none{padding:0;border:none;background:none;color:#9a8869;font-weight:400;font-size:11px}
.tk-edict-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:1px;
  padding-top:5px;border-top:1px dashed rgba(90,70,40,.35);font-size:11.5px;color:#5a4a30}
.tk-delta{white-space:nowrap}
.tk-sep{margin:0 4px;color:#9a8869}
.tk-empty{border:1px dashed rgba(255,244,220,.15);border-radius:10px;padding:20px 12px;text-align:center;color:#80755f;font-size:12px;line-height:1.8}

/* 事件卡 */
.tk-ev-head{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.tk-ev-id{font-size:10px;font-weight:700;letter-spacing:.06em;padding:1px 5px;border-radius:4px;
  background:rgba(150,110,200,.18);color:#c9a8f0;border:1px solid rgba(160,120,210,.4)}
.tk-ev-title{font-family:"Noto Serif SC","Songti SC","STSong","SimSun",Georgia,serif;font-weight:700;font-size:15px;color:#f2dfae;letter-spacing:.05em}
.tk-ev-text{margin:0;font-size:12.5px;color:#cfc2a4;line-height:1.62}
.tk-options{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:5px}
.tk-opt{display:flex;gap:7px;align-items:flex-start;padding:5px 8px 6px;border-radius:8px;
  border:1px solid rgba(255,244,220,.09);background:rgba(255,244,220,.035);transition:border-color .15s}
.tk-opt .k{flex:none;width:20px;height:20px;margin-top:1px;border-radius:5px;display:grid;place-items:center;
  font-family:Georgia,serif;font-weight:700;font-size:12px;background:rgba(255,244,220,.08);color:#e6d6ae;border:1px solid rgba(255,244,220,.15)}
.tk-opt .body{flex:1;display:flex;flex-direction:column;gap:1px}
.tk-opt .lab{font-size:12.5px;color:#f0e6d0;display:flex;align-items:center;gap:5px;flex-wrap:wrap;line-height:1.4}
.tk-opt .fx{font-size:11px;color:#a99c82}
.tk-opt .tick{flex:none;display:flex;gap:3px;align-self:center}
.tk-opt .mark{width:21px;height:21px;border-radius:50%;font-size:10px;font-weight:700;display:grid;place-items:center;
  border:1px solid rgba(255,255,255,.13);color:#6f6552;background:rgba(0,0,0,.18)}
.tk-opt .mark.on.m0{background:rgba(111,155,232,.32);border-color:#6f9be8;color:#e2ecff;box-shadow:0 0 8px rgba(111,155,232,.45)}
.tk-opt .mark.on.m1{background:rgba(217,105,95,.32);border-color:#d9695f;color:#ffe4df;box-shadow:0 0 8px rgba(217,105,95,.45)}
.tk-opt .mark.no{border-style:dashed;color:#5a5244;text-decoration:line-through}
.tk-opt.v0{border-color:rgba(111,155,232,.55);background:rgba(111,155,232,.08)}
.tk-opt.v1{border-color:rgba(217,105,95,.55);background:rgba(217,105,95,.08)}
.tk-opt.v0.v1{border-color:rgba(230,194,90,.65);background:linear-gradient(90deg,rgba(111,155,232,.16),rgba(217,105,95,.16))}
.tk-opt.v0.v1 .k{background:rgba(230,194,90,.28);border-color:rgba(230,194,90,.7);color:#fbe6a4}
.tk-opt.side-only .k{border-color:rgba(230,194,90,.5)}
.tk-side{display:inline-flex;padding:0 5px;border-radius:4px;font-size:10px;font-weight:700;letter-spacing:.05em;line-height:1.5}
.tk-side.inner{background:rgba(111,155,232,.22);color:#c3d6f8;border:1px solid rgba(111,155,232,.5)}
.tk-side.outer{background:rgba(217,105,95,.22);color:#f8c7c1;border:1px solid rgba(217,105,95,.5)}
.tk-votebar{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11.5px;color:#b4a789;padding-top:1px;line-height:1.5}
.tk-vtag{display:inline-flex;align-items:center;padding:0 6px;border-radius:4px;font-weight:700;font-size:10.5px;letter-spacing:.04em;line-height:1.6;white-space:nowrap}
.tk-vtag.ok{background:rgba(110,190,130,.16);color:#9fe0ad;border:1px solid rgba(110,190,130,.42)}
.tk-vtag.warn{background:rgba(240,160,74,.16);color:#f6bf80;border:1px solid rgba(240,160,74,.45)}
.tk-vtag.bad{background:rgba(224,112,107,.18);color:#ffa39e;border:1px solid rgba(224,112,107,.45)}
.tk-vtag.plain{background:rgba(255,244,220,.07);color:#d6c8a8;border:1px solid rgba(255,244,220,.16)}
.tk-vsep{color:#6f6552}
.tk-vtag.secret{background:rgba(170,120,220,.18);color:#d4b6fa;border:1px solid rgba(170,120,220,.5)}

/* 密报（私信小笺：只有本座看得到） */
.tk-note{position:relative;display:flex;flex-direction:column;gap:4px;padding:8px 11px 9px;border-radius:9px;
  color:#2a2118;border:1px dashed #8a6a9a;
  background:
    radial-gradient(120% 90% at 0% 0%,rgba(120,80,150,.16),transparent 55%),
    linear-gradient(180deg,#efe6d2,#ddcfb2);
  box-shadow:0 6px 14px rgba(0,0,0,.38),inset 0 0 22px rgba(120,80,150,.12)}
.tk-note-top{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.tk-note-seal{font-size:10px;font-weight:700;letter-spacing:.14em;padding:1px 6px;border-radius:4px;color:#f4e9ff;background:#5a3d74}
.tk-note-who{margin-left:auto;font-size:10.5px;color:#6b5c72}
.tk-note-line{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11.5px;color:#4d3e55}
.tk-note-line b{color:#241708}
.tk-note-line .tk-delta{font-weight:700}
.tk-note-text{margin:0;font-size:12px;color:#3d3147;line-height:1.6}
.tk-note .tk-vtag.risk{background:rgba(224,112,107,.2);color:#8f2a1c;border:1px solid rgba(180,70,60,.45)}
.tk-note .tk-vtag.boon{background:rgba(110,190,130,.22);color:#1b5e34;border:1px solid rgba(70,140,90,.45)}
.tk-note-empty{border:1px dashed rgba(170,120,220,.35);border-radius:9px;padding:10px 12px;text-align:center;color:#9b8f7a;font-size:11.5px}

/* 双臣手牌区 */
.tk-seats{display:flex;flex-direction:column;gap:6px}
.tk-seat{display:flex;align-items:center;gap:9px;padding:6px 9px;border-radius:10px;flex-wrap:wrap;
  border:1px solid rgba(255,244,220,.08);background:rgba(255,244,220,.028)}
.tk-seat.active{border-color:rgba(230,194,90,.55);background:linear-gradient(90deg,rgba(230,194,90,.11),rgba(255,244,220,.02))}
.tk-seat .who{display:flex;align-items:center;gap:6px;flex:none;flex-wrap:wrap}
.tk-role{font-family:"Noto Serif SC","Songti SC","STSong","SimSun",Georgia,serif;font-weight:700;font-size:13.5px;color:#f2dfae;letter-spacing:.05em}
.tk-rbadge{font-size:10px;font-weight:700;padding:1px 6px;border-radius:4px;letter-spacing:.06em;white-space:nowrap}
.tk-rbadge.inner{background:rgba(111,155,232,.2);color:#b9d0f7;border:1px solid rgba(111,155,232,.45)}
.tk-rbadge.outer{background:rgba(217,105,95,.2);color:#f7c1bb;border:1px solid rgba(217,105,95,.45)}
.tk-rbadge.turn{background:rgba(230,194,90,.22);color:#fbe6a4;border:1px solid rgba(230,194,90,.6)}
.tk-rbadge.dim{background:rgba(255,244,220,.06);color:#a99c82;border:1px solid rgba(255,244,220,.14)}
.tk-cards{display:flex;gap:5px;flex-wrap:wrap;align-items:center;flex:1}
.tk-card{display:inline-flex;align-items:baseline;gap:3px;height:30px;padding:0 9px;border-radius:6px;
  border:1px solid var(--line);background:linear-gradient(180deg,var(--bg1),var(--bg2));color:var(--fg);
  font-size:12.5px;font-weight:700;letter-spacing:.05em;line-height:30px;white-space:nowrap;
  box-shadow:0 2px 5px rgba(0,0,0,.4),inset 0 1px 0 rgba(255,255,255,.16)}
.tk-card i{font-style:normal;font-weight:400;font-size:9.5px;opacity:.6;letter-spacing:0}
.tk-card.tk-char{--bg1:#3c2d12;--bg2:#211708;--fg:#f6dd94;--line:rgba(230,194,90,.7);padding:0 9px 0 6px}
.tk-card.tk-char em{font-style:normal;font-size:9px;font-weight:700;letter-spacing:.08em;padding:0 3px;border-radius:3px;
  background:rgba(230,194,90,.25);color:#fbe6a4;margin-right:3px}
.tk-card.emptycard{border:1px dashed rgba(255,244,220,.16);background:none;color:#6f6552;font-weight:400;font-size:11px;box-shadow:none}
.tk-handmeta{flex:none;font-size:11px;color:#8d8169;display:flex;gap:7px;align-items:center;white-space:nowrap}
.tk-handmeta b{color:#d6c8a8;font-weight:600}

/* 旗标 / 传令 */
.tk-flags{display:flex;gap:5px;flex-wrap:wrap;margin-top:-3px}
.tk-flag{font-size:10.5px;padding:1px 7px;border-radius:999px;color:#d8c38c;background:rgba(201,162,39,.1);border:1px solid rgba(201,162,39,.3);letter-spacing:.04em}
.tk-log{display:flex;gap:8px;align-items:flex-start;padding-top:7px;border-top:1px solid rgba(201,162,39,.16);font-size:11.5px;color:#a4977f}
.tk-log-title{flex:none;font-size:10.5px;letter-spacing:.2em;color:#8a6f33;padding-top:1px;font-weight:700}
.tk-log ul{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:1px;min-width:0}
.tk-log li{padding:0;line-height:1.55}
.tk-log li::before{content:"›";margin-right:5px;color:#8a6f33}
.tk-log li:last-child{color:#d9cbaa}

/* 终局横幅 */
.tk-end{display:flex;gap:12px;align-items:stretch;padding:11px 13px;border-radius:12px;position:relative;overflow:hidden;
  border:1px solid rgba(230,194,90,.62);
  background:linear-gradient(120deg,rgba(74,56,20,.94),rgba(28,20,10,.96) 58%,rgba(18,13,8,.97));
  box-shadow:0 10px 28px rgba(0,0,0,.5),inset 0 0 44px rgba(230,194,90,.09)}
.tk-end.loss{border-color:rgba(190,70,60,.68);
  background:linear-gradient(120deg,rgba(70,24,20,.94),rgba(26,14,12,.96) 58%,rgba(13,8,7,.97));
  box-shadow:0 10px 28px rgba(0,0,0,.5),inset 0 0 44px rgba(190,70,60,.11)}
.tk-end-seal{flex:none;width:46px;display:grid;place-items:center;border-radius:8px;writing-mode:vertical-rl;
  font-family:"Noto Serif SC","Songti SC","STSong",serif;font-weight:700;font-size:15px;letter-spacing:.16em;
  border:1.5px solid #e6c25a;color:#f6dd94;background:rgba(230,194,90,.08)}
.tk-end.loss .tk-end-seal{border-color:#d9695f;color:#ffb0a8;background:rgba(217,105,95,.08)}
.tk-end-body{display:flex;flex-direction:column;gap:3px;min-width:0}
.tk-end-kicker{font-size:10.5px;letter-spacing:.26em;color:#b39a5f}
.tk-end-title{font-family:"Noto Serif SC","Songti SC","STSong","SimSun",Georgia,serif;font-weight:700;font-size:21px;color:#f8e4a6;letter-spacing:.14em;line-height:1.2}
.tk-end.loss .tk-end-title{color:#ffc9c2}
.tk-end-text{margin:0;font-size:12.5px;color:#d9cdb2;line-height:1.66}
.tk-end-foot{margin-top:2px;font-size:11px;color:#a4977f;display:flex;gap:8px;flex-wrap:wrap}
.tk-wait{display:grid;place-items:center;flex:1;min-height:220px;color:#80755f;font-size:12.5px;letter-spacing:.1em}

/* 窄容器（回放侧栏 440px 等） */
@container tk (max-width:720px){
  .tk-main{grid-template-columns:minmax(0,1fr)}
  .tk-tracks{grid-template-columns:repeat(5,minmax(0,1fr))}
  .tk-debt{grid-column:1 / -1;flex-direction:row;align-items:center;gap:10px}
  .tk-debt .tk-track-top{width:auto}
  .tk-debt-bar{flex:1;min-width:60px}
  .tk-debt-hint{white-space:nowrap}
}
@container tk (max-width:470px){
  .tk-inner{padding:9px 9px 11px;gap:8px}
  .tk-name{font-size:16px}
  .tk-track{padding:5px 6px 6px}
  .tk-track-name{letter-spacing:.02em}
  .tk-card{height:27px;line-height:27px;padding:0 7px;font-size:12px}
}
`

// ---------------------------------------------------------------------------
// 渲染片段
// ---------------------------------------------------------------------------

function renderHeader(tk) {
  let phaseCls = 'tk-phase-' + esc(tk.phase)
  let phaseTxt = PHASE_LABEL[tk.phase] || tk.phase
  if (tk.phase === 'play' && tk.toAct >= 0) {
    phaseCls += ' s' + tk.toAct
    phaseTxt += ' · ' + (ROLE_NAMES[tk.toAct] || ('座位' + tk.toAct))
  } else if (tk.phase === 'over') {
    phaseTxt = '终局 · ' + (tk.endingTitle || tk.ending || '落幕')
  }
  const crest = '<svg viewBox="0 0 24 24" width="19" height="19" fill="currentColor" aria-hidden="true">'
    + '<path d="M2.5 7.5l4.2 4L12 4l5.3 7.5 4.2-4-1.8 10.2H4.3L2.5 7.5zM4.6 19h14.8v2H4.6v-2z"/></svg>'
  const chips = [
    '<span class="tk-chip tk-court">第 <b>' + tk.court + '</b> / ' + tk.maxCourts + ' 朝会</span>',
    '<span class="tk-chip ' + phaseCls + '">' + esc(phaseTxt) + '</span>',
    tk.spectator ? '<span class="tk-chip">观战视角</span>' : '',
  ].join('')
  return '<header class="tk-head">'
    + '<div class="tk-brand"><div class="tk-crest">' + crest + '</div>'
    + '<div><div class="tk-name">双王共治</div><div class="tk-sub">林登王国 · 白塔城</div></div></div>'
    + '<div class="tk-meta">' + chips + '</div>'
    + '</header>'
}

function renderTracks(tk) {
  const cells = TRACKS.map((t) => {
    const v = Math.max(0, Math.min(10, Math.round(num(tk.tracks[t.key], 0))))
    const tone = trackTone(t, v)
    const col = TONE_COLOR[tone] || t.color
    let pips = ''
    for (let i = 0; i < 10; i++) pips += '<span class="tk-pip' + (i < v ? ' on' : '') + '"></span>'
    return '<div class="tk-track ' + tone + '" style="--c:' + col + '">'
      + '<div class="tk-track-top"><span class="tk-track-name">' + esc(t.key) + '</span>'
      + '<span class="tk-track-val">' + v + '<i>/10</i></span></div>'
      + '<div class="tk-pips">' + pips + '</div></div>'
  }).join('')
  const dt = Math.max(1, tk.debtTotal)
  const pct = Math.max(0, Math.min(100, Math.round((tk.debt / dt) * 100)))
  const debt = '<div class="tk-debt">'
    + '<div class="tk-track-top"><span class="tk-track-name">圣债</span>'
    + '<span class="tk-track-val" style="--c:#f0d27a">' + tk.debt + '<i>/' + tk.debtTotal + '</i></span></div>'
    + '<div class="tk-debt-bar"><div class="tk-debt-fill" style="width:' + pct + '%"></div></div>'
    + '<div class="tk-debt-hint">' + (tk.debt <= 0 ? '已清偿' : '一张金币抵 ' + tk.goldPerDebt + ' 点') + '</div>'
    + '</div>'
  return '<section class="tk-tracks">' + cells + debt + '</section>'
}

function renderFlags(tk) {
  if (!tk.flags.length) return ''
  return '<div class="tk-flags">' + tk.flags.map((f) => '<span class="tk-flag">⚑ ' + esc(f) + '</span>').join('') + '</div>'
}

function renderEdict(e) {
  const dl = num(e.days_left, 1)
  const dueTone = dl <= 1 ? 'crit' : dl <= 2 ? 'warn' : ''
  const cat = String(e.category || '—')
  const catCol = CAT_TONE[cat] || CAT_TONE['—']
  const dueTxt = dl <= 1 ? '今朝到期' : '留 ' + dl + ' 朝会'
  const slots = e.slots || {}
  const row = (side, label) => {
    const arr = Array.isArray(slots[side]) ? slots[side] : []
    if (!arr.length) return ''
    const chips = arr.map((s) => (s && s.filled
      ? '<span class="tk-slot filled">✓ ' + esc(s.label) + '</span>'
      : '<span class="tk-slot">' + esc((s && s.label) || '?') + '</span>')).join('')
    return '<div class="tk-slotrow"><span class="tk-sbadge ' + side + '">' + label + '</span>' + chips + '</div>'
  }
  return '<article class="tk-edict ' + dueTone + '">'
    + '<div class="tk-edict-top">'
    + '<span class="tk-eid">' + esc(e.id) + '</span>'
    + '<span class="tk-cat" style="background:' + catCol + '">' + esc(cat) + '</span>'
    + '<span class="tk-due ' + dueTone + '">' + esc(dueTxt) + ' · 第 ' + esc(e.due) + ' 朝会结算</span>'
    + '</div>'
    + '<div class="tk-edict-title">' + esc(e.title) + '</div>'
    + '<p class="tk-edict-text">' + esc(e.text) + '</p>'
    + row('inner', '内务') + row('outer', '外务')
    + '<div class="tk-edict-foot"><span>喂饱此命 <span class="tk-muted">·</span> ' + rewardHtml(e.reward) + '</span>'
    + '<span class="tk-muted">内务剩 ' + num(e.inner_left, 0) + ' 槽 · 外务剩 ' + num(e.outer_left, 0) + ' 槽</span></div>'
    + '</article>'
}

function renderTable(tk) {
  const body = tk.table.length
    ? '<div class="tk-edicts">' + tk.table.map(renderEdict).join('') + '</div>'
    : '<div class="tk-empty">御案空着。<br>钟摆王今日无命——下一道总会有。</div>'
  return '<div class="tk-table">'
    + '<div class="tk-sec"><span class="tk-sec-title">王命</span>'
    + '<span class="tk-hint">御案 ' + tk.table.length + ' / 2 · 到期未喂饱 → 绞架与乌鸦</span></div>'
    + body + '</div>'
}

function renderVoteBar(ev) {
  const opts = Array.isArray(ev.options) ? ev.options : []
  const optOf = (k) => opts.find((o) => o && o.key === k) || null
  if (ev.auto) {
    return '<div class="tk-votebar"><span class="tk-vtag plain">御前自决</span><span>不经廷议，直接结算</span></div>'
  }
  const votes = Array.isArray(ev.votes) ? ev.votes : ['', '']
  const v0 = String(votes[0] || '')
  const v1 = String(votes[1] || '')
  const pill = (seat, k) => {
    if (!k) return ''
    const st = seat === 0 ? 'border-color:rgba(111,155,232,.6);color:#c3d6f8' : 'border-color:rgba(217,105,95,.6);color:#f8c7c1'
    return '<span class="tk-vtag plain" style="' + st + '">' + ROLE_SHORT[seat] + ' → ' + esc(k.toUpperCase()) + '</span>'
  }
  if (!v0 && !v1) {
    return '<div class="tk-votebar"><span>两位大臣同时亮票：普通选项两票一致才生效；相左则僵持（无效果，王意 +1）；专属选项一人拍板即执行。</span></div>'
  }
  const marks = pill(0, v0) + pill(1, v1)
  const opt0 = v0 ? optOf(v0) : null
  const opt1 = v1 ? optOf(v1) : null
  let verdict = ''
  if (ev.stalled) {
    verdict = '<span class="tk-vtag warn">僵持</span><span>两票相左：无效果，王意 +1</span>'
  } else if (v0 && v1 && v0 === v1) {
    verdict = '<span class="tk-vtag ok">一致执行</span><span>「' + esc(opt0 ? opt0.label : v0) + '」</span>'
  } else if ((opt0 && opt0.side) || (opt1 && opt1.side)) {
    const who = opt0 && opt0.side ? 0 : 1
    const o = who === 0 ? opt0 : opt1
    verdict = '<span class="tk-vtag ok">专属拍板</span><span>' + ROLE_SHORT[who] + '独断：「' + esc(o.label) + '」</span>'
  } else {
    verdict = '<span class="tk-vtag plain">亮票中</span><span>等待另一方亮票…</span>'
  }
  return '<div class="tk-votebar">' + marks + '<span class="tk-vsep">｜</span>' + verdict + '</div>'
}

function renderEvent(tk) {
  const ev = tk.event
  if (!ev) {
    return '<div class="tk-panel tk-event">'
      + '<div class="tk-sec"><span class="tk-sec-title">今日事件</span></div>'
      + '<div class="tk-empty" style="padding:16px 10px">钟摆平稳。<br>今日无事件，专心喂王命。</div>'
      + '</div>'
  }
  const votes = Array.isArray(ev.votes) ? ev.votes : ['', '']
  const opts = Array.isArray(ev.options) ? ev.options : []
  const list = opts.map((o) => {
    const key = String(o.key || '')
    const voted = [0, 1].filter((s) => String(votes[s] || '') === key)
    const cls = ['tk-opt', o.side ? 'side-only' : '']
    if (voted.indexOf(0) >= 0) cls.push('v0')
    if (voted.indexOf(1) >= 0) cls.push('v1')
    const marks = [0, 1].map((s) => {
      const avail = !Array.isArray(o.available) || o.available[s] !== false
      const on = voted.indexOf(s) >= 0
      const c = ['mark', 'm' + s]
      if (on) c.push('on')
      if (!avail) c.push('no')
      const tip = avail ? ROLE_NAMES[s] + (on ? ' 已投此项' : ' 可投') : ROLE_NAMES[s] + ' 不能投此项'
      return '<span class="' + c.join(' ') + '" title="' + esc(tip) + '">' + ROLE_SHORT[s].charAt(0) + '</span>'
    }).join('')
    const sideTag = o.side ? '<span class="tk-side ' + esc(o.side) + '">' + (o.side === 'inner' ? '内务专属' : '外务专属') + '</span>' : ''
    return '<li class="' + cls.join(' ') + '">'
      + '<span class="k">' + esc(key.toUpperCase()) + '</span>'
      + '<div class="body"><div class="lab"><span>' + esc(o.label) + '</span>' + sideTag + '</div>'
      + '<div class="fx">' + esc(o.effects || '') + '</div></div>'
      + '<div class="tick">' + marks + '</div>'
      + '</li>'
  }).join('')
  const stalledTag = ev.stalled ? '<span class="tk-vtag warn">僵持</span>' : ''
  const rumoredTag = ev.rumored ? '<span class="tk-vtag secret" title="两位大臣各收到一份密报，内容只有本人可见">有密情</span>' : ''
  return '<div class="tk-panel tk-event">'
    + '<div class="tk-sec"><span class="tk-sec-title">今日事件</span>'
    + '<span class="tk-hint">' + (ev.auto ? '自动结算' : '同时亮票 · 一致才执行') + '</span></div>'
    + '<div class="tk-ev-head"><span class="tk-ev-id">' + esc(ev.id) + '</span>'
    + '<span class="tk-ev-title">' + esc(ev.title) + '</span>' + stalledTag + rumoredTag + '</div>'
    + '<p class="tk-ev-text">' + esc(ev.text) + '</p>'
    + (opts.length ? '<ul class="tk-options">' + list + '</ul>' : '')
    + renderVoteBar(ev)
    + '</div>'
}

function renderNote(tk) {
  const ev = tk.event
  if (!ev || ev.auto) return ''
  const note = tk.you && tk.you.note && typeof tk.you.note === 'object' ? tk.you.note : null
  if (!note) {
    if (!ev.rumored) return ''
    return '<div class="tk-panel">'
      + '<div class="tk-sec"><span class="tk-sec-title">今日密报</span>'
      + '<span class="tk-hint">仅本人可见</span></div>'
      + '<div class="tk-note-empty">两位大臣各收到一份密报——内容只有本人看得到。</div></div>'
  }
  const seat = tk.you && tk.you.seat != null ? num(tk.you.seat, 0) : num(tk.youSeat, 0)
  const who = ROLE_NAMES[seat] || '本座'
  const track = String(note.track || '')
  const delta = Math.round(Number(note.delta) || 0)
  const kind = note.kind === 'risk' || note.kind === 'boon' ? note.kind : (delta < 0 ? 'risk' : 'boon')
  const kindTxt = kind === 'risk' ? '暗坑' : '利好'
  const optTxt = note.opt_label ? ('「' + esc(String(note.opt_label)) + '」') : esc(String(note.opt || '?'))
  const raw = note.text ? String(note.text) : ''
  // 卡面已有「密报」封条，正文里的前缀去掉免得重复
  const body = raw.replace(/^密报[（(]仅你可见[）)][：:]\s*/, '')
  const chip = track ? deltaChip(track, delta) : ''
  return '<div class="tk-panel">'
    + '<div class="tk-sec"><span class="tk-sec-title">今日密报</span>'
    + '<span class="tk-hint">仅你可见 · 摊不摊牌随你</span></div>'
    + '<div class="tk-note">'
    + '<div class="tk-note-top"><span class="tk-note-seal">密报</span>'
    + '<span class="tk-vtag ' + kind + '">' + kindTxt + '</span>'
    + '<span class="tk-note-who">' + esc(who) + ' · 私览</span></div>'
    + '<div class="tk-note-line"><span>指向</span><b>' + optTxt + '</b>'
    + '<span>若最终执此项：</span>' + chip + '</div>'
    + (body ? '<p class="tk-note-text">' + esc(body) + '</p>' : '')
    + '</div></div>'
}

function cardChip(name, id) {
  const t = CARD_TONE[name] || CARD_FALLBACK
  return '<span class="tk-card" style="--bg1:' + t[0] + ';--bg2:' + t[1] + ';--fg:' + t[2] + ';--line:' + t[3]
    + '" title="手牌 ' + esc(name) + '（' + esc(id) + '）">' + esc(name) + '<i>' + esc(id) + '</i></span>'
}

function charChip(c) {
  const id = c && c.id != null ? c.id : ''
  const name = c && c.name != null ? c.name : ''
  return '<span class="tk-card tk-char" title="人物牌 ' + esc(name) + '（' + esc(id) + '）：可顶同侧 2 槽">'
    + '<em>人物</em>' + esc(name) + '</span>'
}

function renderSeat(tk, seat) {
  const role = ROLE_NAMES[seat] || ('座位 ' + seat)
  const side = SIDE_KEYS[seat] || 'inner'
  const hand = Array.isArray(tk.hands[seat]) ? tk.hands[seat].filter(Boolean) : []
  const chars = Array.isArray(tk.chars[seat]) ? tk.chars[seat].filter(Boolean) : []
  const active = tk.phase === 'play' && tk.toAct === seat
  const mine = tk.you && Number(tk.you.seat) === seat ? tk.you : null
  const deckLeft = Array.isArray(tk.decksLeft) && tk.decksLeft[seat] != null ? num(tk.decksLeft[seat], 0) : null
  const cards = hand.map((h) => cardChip(h.card, h.id)).join('')
    + chars.map(charChip).join('')
    + (hand.length || chars.length ? '' : '<span class="tk-card emptycard">空手</span>')
  let badge = ''
  if (tk.phase === 'play') {
    if (active) badge = '<span class="tk-rbadge turn">出牌中</span>'
    else if (mine && mine.finished) badge = '<span class="tk-rbadge dim">已收手</span>'
  } else if (tk.phase === 'vote' && tk.event && !tk.event.auto) {
    const mv = Array.isArray(tk.event.votes) ? String(tk.event.votes[seat] || '') : ''
    badge = mv
      ? '<span class="tk-rbadge turn">已投 ' + esc(mv.toUpperCase()) + '</span>'
      : '<span class="tk-rbadge dim">待亮票</span>'
  }
  const meta = ['<span>手牌 <b>' + hand.length + '</b></span>']
  if (tk.phase === 'play' && mine && typeof mine.plays_left === 'number' && !mine.finished) {
    meta.push('<span>余 <b>' + num(mine.plays_left, 0) + '</b> 次出牌</span>')
  }
  if (deckLeft != null) meta.push('<span>牌库 <b>' + deckLeft + '</b></span>')
  return '<div class="tk-seat ' + side + (active ? ' active' : '') + '">'
    + '<div class="who"><span class="tk-role">' + esc(role) + '</span>'
    + '<span class="tk-rbadge ' + side + '">' + SIDE_LABELS[seat] + '</span>' + badge + '</div>'
    + '<div class="tk-cards">' + cards + '</div>'
    + '<div class="tk-handmeta">' + meta.join('') + '</div>'
    + '</div>'
}

function renderSeats(tk) {
  return '<section class="tk-panel tk-seats">'
    + '<div class="tk-sec"><span class="tk-sec-title">双臣 · 明牌</span>'
    + '<span class="tk-hint">手牌双方可见 · 人物牌不占手牌上限</span></div>'
    + renderSeat(tk, 0) + renderSeat(tk, 1)
    + '</section>'
}

function renderLog(tk) {
  const lines = tk.events.length ? tk.events : tk.history.slice(-2)
  if (!lines.length) return ''
  const show = lines.slice(-3)
  return '<section class="tk-log"><span class="tk-log-title">传令</span><ul>'
    + show.map((s) => '<li>' + esc(s) + '</li>').join('')
    + '</ul></section>'
}

function renderEnd(tk) {
  const e = ENDINGS[tk.ending] || null
  const title = (e && e.title) || tk.endingTitle || tk.ending || '落幕'
  const win = tk.outcome ? tk.outcome === 'win' : !!(e && e.win)
  const text = e && e.text ? e.text : ''
  const kindTxt = e && e.kind === 'instant' ? '即时结局' : '终章结局'
  const t = TRACKS.map((x) => esc(x.key) + ' ' + Math.round(num(tk.tracks[x.key], 0))).join(' · ')
  return '<section class="tk-end ' + (win ? 'win' : 'loss') + '">'
    + '<div class="tk-end-seal">' + (win ? '善终' : '劫终') + '</div>'
    + '<div class="tk-end-body">'
    + '<div class="tk-end-kicker">' + (win ? 'WIN' : 'LOSE') + ' · ' + kindTxt + ' · 第 ' + tk.court + ' 朝会</div>'
    + '<div class="tk-end-title">' + esc(title) + '</div>'
    + (text ? '<p class="tk-end-text">' + esc(text) + '</p>' : '')
    + '<div class="tk-end-foot"><span>' + t + ' · 圣债 ' + tk.debt + '/' + tk.debtTotal + '</span></div>'
    + '</div>'
    + '</section>'
}

function render(tk) {
  return [
    tk.over ? renderEnd(tk) : '',
    renderHeader(tk),
    renderTracks(tk),
    renderFlags(tk),
    '<section class="tk-main">' + renderTable(tk) + '<div class="tk-col">' + renderEvent(tk) + renderNote(tk) + '</div>' + '</section>',
    renderSeats(tk),
    renderLog(tk),
  ].join('')
}

function renderWaiting() {
  return '<div class="tk-wait">等待朝会开始…</div>'
}

// ---------------------------------------------------------------------------
// 渲染器（契约：create → mount / update / seek / destroy / labels）
// ---------------------------------------------------------------------------

export function create() {
  let inner = null
  let last = null

  function paint() {
    if (!inner) return
    inner.innerHTML = last ? render(last) : renderWaiting()
  }

  return {
    mount(host, ctx) {
      const opts = ctx || {}
      const style = opts.style || {}
      const primary = style.primary || '#c9a227'
      const board = style.board || '#1a1410'
      host.innerHTML =
        '<style>' + CSS + '</style>'
        + '<div class="tk-root" data-sandbox="two-kingdoms" style="--gold:' + esc(primary) + ';--board:' + esc(board) + '">'
        + '<div class="tk-bg"></div>'
        + '<div class="tk-scroll"><div class="tk-inner"></div></div>'
        + '</div>'
      inner = host.querySelector('.tk-inner')
      paint()
    },
    update(frame) {
      const tk = frame && frame.extra ? frame.extra['two-kingdoms'] : null
      last = tk && typeof tk === 'object' ? tk : null
      paint()
    },
    seek(tick, frame) {
      if (frame) this.update(frame)
    },
    destroy() {
      inner = null
      last = null
    },
    labels: {
      action: (raw) => actionLabel(raw),
      score: '朝会分',
      event: () => null,
    },
  }
}

// ---------------------------------------------------------------------------
// adapt：raw 帧 → ViewFrame（只做字段归一与改名，不做业务判断；认不出就 throw）
// ---------------------------------------------------------------------------

function isVisible(v) {
  return !!(v && typeof v === 'object' && v.tracks && typeof v.tracks === 'object')
}

function buildFrame(src, priv, meta) {
  const tracks = {}
  for (const t of TRACKS) tracks[t.key] = num(src.tracks[t.key], 0)
  const tk = {
    tick: num(meta.tick, 0),
    court: num(src.court, 1),
    maxCourts: num(src.max_courts, 40),
    phase: String(src.phase || 'start'),
    toAct: num(src.to_act, -1),
    tracks,
    debt: num(src.debt, 0),
    debtTotal: num(src.debt_total, 20),
    goldPerDebt: num(src.gold_per_debt, 2),
    hands: Array.isArray(src.hands) ? src.hands : [[], []],
    chars: Array.isArray(src.chars) ? src.chars : [[], []],
    decksLeft: Array.isArray(src.decks_left) ? src.decks_left : [0, 0],
    table: Array.isArray(src.table) ? src.table.filter(Boolean) : [],
    event: src.event && typeof src.event === 'object' ? src.event : null,
    flags: Array.isArray(src.flags) ? src.flags.map(String) : [],
    events: Array.isArray(src.events) ? src.events.map(String) : [],
    history: Array.isArray(src.history) ? src.history.map(String) : [],
    over: !!meta.over || !!src.over,
    outcome: String(meta.outcome || src.outcome || ''),
    ending: String(meta.ending || src.ending || ''),
    endingTitle: String(meta.endingTitle || src.ending_title || ''),
    youSeat: num(meta.youSeat, 0),
    you: priv || null,
    spectator: !!meta.spectator,
    scores: Array.isArray(meta.scores) ? meta.scores : null,
  }
  return { size: num(meta.size, 0), players: [], food: [], turn: tk.tick, extra: { 'two-kingdoms': tk } }
}

export const adapt = {
  live(raw, ctx) {
    if (!raw || typeof raw !== 'object') throw new Error('two-kingdoms: raw 帧为空')
    const type = raw.type
    if (type && type !== 'state' && type !== 'end') throw new Error('two-kingdoms: 不认识的帧类型 ' + type)
    if (!isVisible(raw)) throw new Error('two-kingdoms: raw 帧缺 visible 字段（tracks）')
    const priv = raw['private'] && typeof raw['private'] === 'object' ? raw['private'] : null
    let youSeat = 0
    if (priv && priv.seat != null) youSeat = num(priv.seat, 0)
    else youSeat = num(raw.you, 0)
    return buildFrame(raw, priv, {
      tick: raw.tick,
      size: ctx && ctx.size,
      youSeat,
      spectator: !!raw.spectator,
      over: !!raw.over || type === 'end',
      outcome: raw.outcome || raw.team_outcome || '',
      ending: raw.ending || '',
      endingTitle: raw.ending_title || '',
      scores: raw.scores,
    })
  },
  replay(rawTurn, ctx) {
    if (!rawTurn || typeof rawTurn !== 'object' || !Array.isArray(rawTurn.obs)) {
      throw new Error('two-kingdoms: 回放 turn 缺 obs')
    }
    let visible = null
    let priv = null
    let youSeat = 0
    for (const o of rawTurn.obs) {
      if (!o) continue
      if (!visible && isVisible(o.visible)) visible = o.visible
      const p = o['private'] && typeof o['private'] === 'object' ? o['private'] : (o.you && typeof o.you === 'object' ? o.you : null)
      if (!priv && p && p.seat != null) {
        priv = p
        youSeat = num(p.seat, 0)
      }
    }
    if (!visible) throw new Error('two-kingdoms: 回放 turn 缺 visible')
    return buildFrame(visible, priv, {
      tick: rawTurn.t,
      size: ctx && ctx.size,
      youSeat,
      spectator: !!rawTurn.spectator,
      over: !!visible.over,
      outcome: visible.outcome || '',
      ending: visible.ending || '',
      endingTitle: visible.ending_title || '',
    })
  },
}