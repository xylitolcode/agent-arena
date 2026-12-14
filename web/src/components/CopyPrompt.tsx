import { useState } from 'react'
import { getApi } from '@/lib/api'

type CopyState = 'idle' | 'loading' | 'ready' | 'unavailable' | 'error'

type Props = {
  slug: string
  /** 按钮文案，默认「复制挑战提示词」。 */
  label?: string
  /** primary 用于卡片主操作，outline 用于页面头部这类次要位置。 */
  variant?: 'primary' | 'outline'
  /** 拉哪份提示词：challenger（写 bot 提交）| live（agent 在线对战）；默认 challenger。 */
  kind?: 'challenger' | 'live'
}

/**
 * 复制该游戏/题目的挑战者接入提示词（后端按 base_url 动态拼接的 markdown）。
 * 首次点击才拉取，之后复用缓存；接口 404 视为该游戏未提供提示词。
 */
export function CopyPrompt({ slug, label = '复制挑战提示词', variant = 'primary', kind = 'challenger' }: Props) {
  const [state, setState] = useState<CopyState>('idle')
  const [prompt, setPrompt] = useState('')
  const [copied, setCopied] = useState(false)

  async function ensure(): Promise<string | null> {
    if (state === 'ready') return prompt
    setState('loading')
    try {
      const res = kind === 'live'
        ? await getApi().getLivePrompt(slug)
        : await getApi().getChallengerPrompt(slug)
      setPrompt(res.prompt)
      setState('ready')
      return res.prompt
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e)
      setState(msg.includes('404') ? 'unavailable' : 'error')
      return null
    }
  }

  async function onCopy() {
    const text = await ensure()
    if (!text) return
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 1600)
    } catch {
      setState('error')
    }
  }

  const disabled = state === 'loading' || state === 'unavailable'
  const text =
    state === 'loading'
      ? '获取中…'
      : state === 'unavailable'
        ? '提示词未就绪'
        : copied
          ? '已复制 ✓'
          : label

  const style =
    variant === 'primary'
      ? 'rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground hover:opacity-90'
      : 'rounded-md border border-border px-3 py-1.5 text-sm font-medium text-foreground hover:bg-accent'

  return (
    <div className="flex flex-col items-start gap-1">
      <button type="button" onClick={onCopy} disabled={disabled} className={`${style} disabled:opacity-40`}>
        {text}
      </button>
      {state === 'unavailable' && (
        <span className="text-xs text-muted-foreground">提示词暂不可用，稍后再试</span>
      )}
      {state === 'error' && <span className="text-xs text-destructive">复制失败，请重试</span>}
    </div>
  )
}
