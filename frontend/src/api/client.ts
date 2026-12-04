import { apiBaseUrl } from './runtime'

const API_TOKEN = 'nutrition-api-token'

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export function apiRequest<T>(path: string, method: UniApp.RequestOptions['method'] | 'PATCH' = 'GET', data?: unknown, timeout = 60000): Promise<T> {
  const baseUrl = apiBaseUrl()
  const token = String(uni.getStorageSync(API_TOKEN) || '')
  return new Promise((resolve, reject) => {
    uni.request({
      url: `${baseUrl}${path}`,
      method: method as UniApp.RequestOptions['method'],
      data: data as UniApp.RequestOptions['data'],
      timeout,
      header: token ? { Authorization: `Bearer ${token}` } : {},
      success(response) {
        if (response.statusCode >= 200 && response.statusCode < 300) resolve(response.data as T)
        else {
          const body = response.data as { detail?: unknown } | undefined
          reject(new ApiError(response.statusCode, typeof body?.detail === 'string' ? body.detail : `请求失败 (${response.statusCode})`))
        }
      },
      fail(error) { reject(new ApiError(0, error.errMsg || '无法连接本地 API')) },
    })
  })
}

export function query(values: Record<string, string | number | null | undefined>) {
  const params = Object.entries(values).filter(([, value]) => value !== undefined && value !== null && value !== '')
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
  return params.length ? `?${params.join('&')}` : ''
}
