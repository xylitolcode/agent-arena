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
    // 不替游戏选渲染器：manifest 没声明就是空，页面会提示画不出来（历史上这里默认过 grid2d，属平台替游戏做主）
    board: g.frontend?.board || '',
    viewer: g.frontend?.viewer,
    version: g.ruleset_version,
    size,
    style: { primary: colors.primary, board: colors.board },
    minPlayers: Number(g.min_players) || undefined,
    maxPlayers: Number(g.max_players) || undefined,
    teams: g.teams ? { count: Number(g.teams.count) || 0, size: Number(g.teams.size) || 0 } : undefined,
    teamLabels: g.teams?.labels?.length ? [...g.teams.labels] : undefined,
    sandbox: g.frontend?.sandbox ?? null,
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
    if (slug) {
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
    }
    return () => {
      alive = false
    }
  }, [slug])

  return { descriptor, error }
}

/**
 * 缺省游戏 slug：没有显式指定时，从 GET /api/games 里挑第一个可交互对局。
 * 平台不许写死具体游戏 slug（GAME-DEV.md「平台插槽与沙盘归属」硬约束）。
 */
export function useDefaultGameSlug(preferred?: string | null): string | null {
  const [slug, setSlug] = useState<string | null>(preferred || null)
  useEffect(() => {
    if (preferred) {
      setSlug(preferred)
      return
    }
    let alive = true
    getApi()
      .listGames()
      .then((list) => {
        if (!alive) return
        const first = list.find((g) => g.protocol === 'interactive') ?? list[0]
        if (first) setSlug(first.slug)
      })
      .catch(() => {
        /* 拉不到就保持 null，页面显示加载/错误 */
      })
    return () => {
      alive = false
    }
  }, [preferred])
  return slug
}
