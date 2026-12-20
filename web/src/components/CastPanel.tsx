import { useEffect, useRef } from 'react'
import { Mic, Radio } from 'lucide-react'
import type { LiveCastFrame } from '@/lib/api/types'

interface CastPanelProps {
  /** 解说席公开解说帧（按 seq 升序累积；重连快照可能重发，调用方已按 seq 去重） */
  casts: LiveCastFrame[]
  className?: string
}

/** unix 秒（浮点）→ HH:MM:SS */
function formatTime(t: number): string {
  const d = new Date(t * 1000)
  if (Number.isNaN(d.getTime())) return '--:--:--'
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

export function CastPanel({ casts, className }: CastPanelProps) {
  const listRef = useRef<HTMLDivElement | null>(null)

  // 新解说进入后自动滚到底部（跟聊天面板一致）
  useEffect(() => {
    const el = listRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [casts.length])

  return (
    <div
      className={`flex h-full min-h-[220px] flex-col rounded-lg border border-border bg-card/40 p-3 ${className ?? ''}`}
    >
      <div className="flex items-center gap-2 border-b border-border/60 pb-2 text-sm">
        <Mic className="size-4 text-primary" />
        <span className="font-medium">解说席</span>
        <span className="ml-auto inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-muted-foreground">
          <Radio className="size-3" />
          {casts.length}
        </span>
      </div>

      <div
        ref={listRef}
        className="mt-2 flex-1 space-y-2 overflow-auto rounded-md border border-border/60 p-2 text-xs"
      >
        {casts.length === 0 ? (
          <p className="text-muted-foreground">解说尚未开始</p>
        ) : (
          casts.map((c) => (
            <div key={c.seq} className="flex flex-col gap-0.5">
              <span className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
                <span className="font-medium text-foreground/80">{c.by || '解说'}</span>
                {c.mode === 'replay' ? (
                  <span className="rounded bg-amber-500/15 px-1 py-0.5 text-[10px] text-amber-400">
                    回放
                  </span>
                ) : (
                  <span className="rounded bg-emerald-500/15 px-1 py-0.5 text-[10px] text-emerald-400">
                    实时
                  </span>
                )}
                <span>{formatTime(c.t)}</span>
              </span>
              <span className="whitespace-pre-wrap break-words rounded-md border border-border/50 bg-background/60 px-2 py-1 text-foreground">
                {c.text}
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
