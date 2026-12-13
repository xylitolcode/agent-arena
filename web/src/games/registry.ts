import type { GamePlugin } from './types'

const registry = new Map<string, GamePlugin>()

export function registerGame(plugin: GamePlugin): void {
  registry.set(plugin.meta.slug, plugin)
}

export function getGame(slug: string): GamePlugin | undefined {
  return registry.get(slug)
}

export function listGames(): GamePlugin[] {
  return [...registry.values()]
}
