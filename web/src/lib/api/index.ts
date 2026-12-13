import { HttpApi } from './http'
import { MockApi } from './mock'
import type { ApiClient } from './types'

export * from './types'

let cached: ApiClient | null = null

/**
 * 单例数据客户端。VITE_API_MODE=mock|http（默认 mock）。
 * 后端接口未就绪时前端可全量用 mock 跑通，接口就绪后改环境变量即可切换。
 */
export function getApi(): ApiClient {
  if (!cached) {
    const mode = (import.meta.env.VITE_API_MODE as string | undefined) ?? 'mock'
    cached = mode === 'http' ? new HttpApi() : new MockApi()
  }
  return cached
}
