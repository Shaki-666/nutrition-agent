import { ApiError } from '../api/client'

export function connectionFailure(cause: unknown) {
  if (cause instanceof ApiError && [401,403].includes(cause.status)) return 'token_error' as const
  if (cause instanceof ApiError && cause.status === 0 && /timeout|timed out|unreachable|ERR_ADDRESS|ERR_NETWORK|网络不可达|无网络/i.test(cause.message)) return 'network_unreachable' as const
  return 'service_unavailable' as const
}

export function friendlyError(cause: unknown, fallback = '操作失败，请稍后重试') {
  if (!(cause instanceof ApiError)) return cause instanceof Error ? cause.message : fallback
  if (cause.status === 0) return connectionFailure(cause)==='network_unreachable'
    ? '网络不可达或连接超时，请检查网络、USB连接及端口转发。'
    : '服务不可用：可能是FastAPI未启动或USB 8000转发未建立，请检查本机服务与连接。'
  if (cause.status === 401 || cause.status === 403) return '个人 Token 无效或已失效，请在高级设置中检查'
  if (cause.status === 404) return '没有找到对应数据，它可能已被删除'
  return cause.message || fallback
}
