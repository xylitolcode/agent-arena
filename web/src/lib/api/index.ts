import { HttpApi } from './http'
import type { ApiClient } from './types'

export * from './types'

let cached: ApiClient | null = null

/** 单例数据客户端：始终走真实后端（同源反代或 VITE_API_BASE）。 */
export function getApi(): ApiClient {
  if (!cached) {
    cached = new HttpApi()
  }
  return cached
}
