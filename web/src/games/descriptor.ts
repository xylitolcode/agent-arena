import { useEffect, useState } from 'react'
import { getApi } from '@/lib/api'
import type { GameInfo } from '@/lib/api'
import type { GameViewDescriptor } from './types'

const DEFAULT_SIZE = 8

/** 由 GET /api/games 的一项派生渲染描述（board/尺寸/配色均来自 manifest）。 */
export function descriptorFromInfo(g: GameInfo): GameViewDescriptor {
  const cfg = (g.default_config ?? {}) as Record<string, unknown>
  const size = Number(cfg.size) > 0 ? Number(cfg.size) : DEFAULT_SIZE
  const colors = (g.frontend?.colors ?? {}) as Record<string, string>
  return {
    slug: g.slug,
    name: g.name,
    board: g.frontend?.board || 'grid2d',
    viewer: g.frontend?.viewer,
    size,
    style: { primary: colors.primary, board: colors.board },
    minPlayers: Number(g.min_players) || undefined,
    maxPlayers: Number(g.max_players) || undefined,
  }
}

/** 拉取某游戏的渲染描述（失败时返回 null，页面可显示 loading / 回退）。 */
export function useGameViewDescriptor(slug: string): {
  descriptor: GameViewDescriptor | null
  error: string | null
} {
  const [descriptor, setDescriptor] = useState<GameViewDescriptor | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    setDescriptor(null)
    setError(null)
    getApi()
      .listGames()
      .then((list) => {
        if (!alive) return
        const g = list.find((x) => x.slug === slug)
        if (g) setDescriptor(descriptorFromInfo(g))
        else setError(`未知游戏: ${slug}`)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '游戏信息加载失败')
      })
    return () => {
      alive = false
    }
  }, [slug])

  return { descriptor, error }
}
