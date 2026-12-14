import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { getApi } from '@/lib/api'
import type { ChatMessage, ChatScope } from '@/lib/api/types'
import { getGuestName, setGuestName } from '@/lib/guest'
import { friendlyBotName } from '@/lib/labels'

export interface ChatSeat {
  seat_index: number
  kind: string
  team: number | null
  owner_id?: string
  bot_name?: string
}

type Tab = 'public' | 'team' | 'dm'

const MAX_BODY = 300

interface ChatPanelProps {
  sessionId: string
  /** 当前网页游客 owner id（guest:xxxx） */
  myOwner: string
  /** 当前游客认领的座位（无 = 纯观战，只读） */
  mySeat: number | null
  seats: ChatSeat[]
  teams?: { count: number; size: number } | null
  teamLabels?: string[]
  /** 从 WS 累积下来的聊天帧（公屏/队内/私聊，服务端按可见范围推） */
  liveMessages: ChatMessage[]
  /** 是否还有效（房间结束/切走后置 false，禁用发送） */
  disabled?: boolean
}

function shortOwner(owner: string): string {
  return owner.replace(/^guest:/, '').slice(0, 6) || '匿名'
}

function tabOf(msg: ChatMessage): Tab {
  if (msg.scope === 'team') return 'team'
  if (msg.scope === 'dm') return 'dm'
  return 'public'
}

export function ChatPanel({
  sessionId,
  myOwner,
  mySeat,
  seats,
  teams,
  teamLabels,
  liveMessages,
  disabled,
}: ChatPanelProps) {
  const [tab, setTab] = useState<Tab>('public')
  const [dmTarget, setDmTarget] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [unread, setUnread] = useState<Record<Tab, number>>({ public: 0, team: 0, dm: 0 })
  const [input, setInput] = useState('')
  const [name, setName] = useState(getGuestName())
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const knownIds = useRef<Set<number>>(new Set())
  const tabRef = useRef<Tab>('public')
  const listRef = useRef<HTMLDivElement | null>(null)
  tabRef.current = tab

  // 换房间：清空本地面板状态，避免上一局的消息/未读串过来
  useEffect(() => {
    knownIds.current = new Set()
    setMessages([])
    setUnread({ public: 0, team: 0, dm: 0 })
    setTab('public')
    setDmTarget('')
    setInput('')
    setError(null)
  }, [sessionId])

  const hasTeams = Boolean(teams && teams.count > 0)
  const canParticipate = mySeat != null && !disabled
  const myTeam = useMemo(() => {
    if (mySeat == null) return null
    return seats.find((s) => s.seat_index === mySeat)?.team ?? null
  }, [mySeat, seats])

  const ingest = useCallback((incoming: ChatMessage[], countUnread: boolean) => {
    if (!incoming.length) return
    const fresh: ChatMessage[] = []
    for (const m of incoming) {
      if (typeof m.id !== 'number' || knownIds.current.has(m.id)) continue
      knownIds.current.add(m.id)
      fresh.push(m)
    }
    if (!fresh.length) return
    setMessages((prev) => [...prev, ...fresh].sort((a, b) => a.id - b.id))
    if (countUnread) {
      const inc: Record<Tab, number> = { public: 0, team: 0, dm: 0 }
      for (const m of fresh) {
        const k = tabOf(m)
        if (k !== tabRef.current) inc[k] += 1
      }
      if (inc.public || inc.team || inc.dm) {
        setUnread((u) => ({
          public: u.public + inc.public,
          team: u.team + inc.team,
          dm: u.dm + inc.dm,
        }))
      }
    }
  }, [])

  // WS 增量帧进入本地消息池；非当前 Tab 的记未读
  useEffect(() => {
    ingest(liveMessages, true)
  }, [liveMessages, ingest])

  // 切 Tab / 换私聊对象：拉对应历史（服务端已按可见范围过滤）+ 清未读
  useEffect(() => {
    setUnread((u) => ({ ...u, [tab]: 0 }))
    if (tab === 'dm' && !dmTarget) return
    let alive = true
    const opts =
      tab === 'public'
        ? { scope: 'public' as const, limit: 100 }
        : tab === 'team'
          ? { scope: 'team' as const, limit: 100 }
          : { scope: 'dm' as const, withOwner: dmTarget, limit: 100 }
    getApi()
      .listMessages(sessionId, opts)
      .then((list) => {
        if (alive) ingest(list, false)
      })
      .catch(() => {
        /* 历史拉不到不致命，继续靠 WS 增量 */
      })
    return () => {
      alive = false
    }
  }, [sessionId, tab, dmTarget, ingest])

  const visible = useMemo(() => {
    return messages.filter((m) => {
      if (tab === 'public') return m.scope === 'public'
      if (tab === 'team') return m.scope === 'team'
      if (m.scope !== 'dm' || !dmTarget) return false
      return (
        (m.sender === myOwner && m.target === dmTarget) ||
        (m.sender === dmTarget && m.target === myOwner)
      )
    })
  }, [messages, tab, dmTarget, myOwner])

  useEffect(() => {
    const el = listRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [visible.length, tab])

  const dmCandidates = useMemo(
    () => seats.filter((s) => s.owner_id && s.owner_id !== myOwner),
    [seats, myOwner],
  )

  const seatLabel = (s: ChatSeat): string => {
    if (s.kind === 'human') return `座位 ${s.seat_index + 1} · 网页玩家`
    if (s.kind === 'agent') return `座位 ${s.seat_index + 1} · 在线 Agent`
    if (s.kind === 'bot') return `座位 ${s.seat_index + 1} · ${friendlyBotName(s.bot_name ?? '')}`
    return `座位 ${s.seat_index + 1}`
  }

  const sendBlockedReason = disabled
    ? '对局已结束'
    : !canParticipate
      ? '观战只读 · 上桌后才能发言'
      : tab === 'team' && myTeam == null
        ? '你不在队伍里，发不了队内频道'
        : tab === 'dm' && !dmTarget
          ? '先选一个私聊对象'
          : null

  const doSend = async () => {
    const body = input.trim()
    if (!body || sending) return
    if (body.length > MAX_BODY) {
      setError(`消息最多 ${MAX_BODY} 字`)
      return
    }
    if (sendBlockedReason) {
      setError(sendBlockedReason)
      return
    }
    setSending(true)
    setError(null)
    try {
      setGuestName(name)
      const scope = tab as ChatScope
      const msg = await getApi().postMessage(sessionId, {
        body,
        scope,
        target: tab === 'dm' ? dmTarget : undefined,
        name,
      })
      ingest([msg], false)
      setInput('')
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSending(false)
    }
  }

  const TabBtn = ({ k, label }: { k: Tab; label: string }) => {
    const n = unread[k]
    return (
      <button
        type="button"
        onClick={() => setTab(k)}
        className={`relative flex-1 rounded-md px-2 py-1 text-xs transition-colors ${
          tab === k
            ? 'bg-primary/15 font-medium text-primary'
            : 'text-muted-foreground hover:bg-accent'
        }`}
      >
        {label}
        {n > 0 && (
          <span className="ml-1 inline-flex min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] leading-4 text-white">
            {n > 99 ? '99+' : n}
          </span>
        )}
      </button>
    )
  }

  return (
    <div className="flex h-full min-h-[420px] flex-col rounded-lg border border-border bg-card/40 p-3">
      <div className="flex items-center gap-2 border-b border-border/60 pb-2">
        <TabBtn k="public" label="公屏" />
        {hasTeams && <TabBtn k="team" label={myTeam != null ? `队内·${teamLabels?.[myTeam] ?? `队${myTeam + 1}`}` : '队内'} />}
        <TabBtn k="dm" label="私聊" />
      </div>

      <div className="flex items-center gap-2 py-2 text-xs">
        <span className="text-muted-foreground">昵称</span>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={32}
          className="min-w-0 flex-1 rounded-md border border-border bg-background px-2 py-1 text-xs"
          placeholder="你的昵称"
        />
      </div>

      {tab === 'dm' && (
        <div className="flex flex-wrap gap-1 pb-2">
          {!canParticipate ? (
            <span className="text-[11px] text-muted-foreground">上桌后才能私聊</span>
          ) : dmCandidates.length === 0 ? (
            <span className="text-[11px] text-muted-foreground">这局没有其他可私聊的玩家</span>
          ) : (
            dmCandidates.map((s) => {
              const owner = s.owner_id as string
              const active = owner === dmTarget
              return (
                <button
                  key={owner}
                  type="button"
                  onClick={() => setDmTarget(owner)}
                  className={`rounded-md border px-2 py-0.5 text-[11px] ${
                    active
                      ? 'border-primary/60 bg-primary/10 text-primary'
                      : 'border-border/60 text-muted-foreground hover:bg-accent'
                  }`}
                  title={owner}
                >
                  {seatLabel(s)}
                </button>
              )
            })
          )}
        </div>
      )}

      <div
        ref={listRef}
        className="flex-1 space-y-1.5 overflow-auto rounded-md border border-border/60 p-2 text-xs"
      >
        {tab === 'dm' && !dmTarget ? (
          <p className="text-muted-foreground">从上方选一个座位开始私聊。</p>
        ) : visible.length === 0 ? (
          <p className="text-muted-foreground">还没有消息。</p>
        ) : (
          visible.map((m) => {
            const mine = m.sender === myOwner
            const who = mine ? '我' : m.sender_name || shortOwner(m.sender)
            const isDm = m.scope === 'dm'
            return (
              <div key={m.id} className={`flex flex-col ${mine ? 'items-end' : 'items-start'}`}>
                <span className="text-[10px] text-muted-foreground">
                  {who}
                  {isDm && mine ? ` → ${shortOwner(m.target)}` : ''}
                  {isDm && !mine ? '（私聊）' : ''}
                </span>
                <span
                  className={`max-w-[85%] whitespace-pre-wrap break-words rounded-md px-2 py-1 ${
                    mine
                      ? 'bg-primary/20 text-foreground'
                      : 'border border-border/50 bg-background/60'
                  }`}
                >
                  {m.body}
                </span>
              </div>
            )
          })
        )}
      </div>

      {error && <p className="pt-1 text-[11px] text-destructive">{error}</p>}
      {sendBlockedReason && (
        <p className="pt-1 text-[11px] text-amber-400">{sendBlockedReason}</p>
      )}

      <div className="flex items-end gap-2 pt-2">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              void doSend()
            }
          }}
          disabled={Boolean(sendBlockedReason) || sending}
          rows={2}
          maxLength={MAX_BODY}
          placeholder={sendBlockedReason ?? '说点什么…（Enter 发送，Shift+Enter 换行）'}
          className="min-h-[44px] flex-1 resize-none rounded-md border border-border bg-background px-2 py-1 text-xs disabled:opacity-50"
        />
        <button
          type="button"
          onClick={() => void doSend()}
          disabled={Boolean(sendBlockedReason) || sending || !input.trim()}
          className="h-[44px] rounded-md bg-primary px-3 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-40"
        >
          发送
        </button>
      </div>
      <p className="pt-1 text-right text-[10px] text-muted-foreground">
        {input.length}/{MAX_BODY}
      </p>
    </div>
  )
}
