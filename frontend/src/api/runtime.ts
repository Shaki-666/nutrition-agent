// Resource builds are still local development; Vite DEV is not the deployment mode.
export const applicationEnvironment = () => import.meta.env.VITE_APP_ENV === 'production' ? 'production' : 'local'
export function normalizeApiUrl(value: string) {
  // The native uni-app service VM does not provide the browser URL global.
  const text=value.trim(),match=/^(https?):\/\/(\[[0-9a-f:.]+\]|[a-z0-9.-]+)(?::(\d{1,5}))?(\/[^?#\s]*)?$/i.exec(text)
  if (!match||text.length>2048||(match[3]&&(+match[3]<1||+match[3]>65535))) throw new Error('API地址必须是无账号、查询参数的HTTP/HTTPS地址')
  if (applicationEnvironment() === 'production' && match[1].toLowerCase() !== 'https') throw new Error('生产环境必须使用HTTPS API')
  return text.replace(/\/$/, '')
}
export function defaultApiBaseUrl() {
  const configured = import.meta.env.VITE_API_BASE_URL as string | undefined
  if (configured) return normalizeApiUrl(configured)
  if (applicationEnvironment() === 'production') throw new Error('生产构建必须配置VITE_API_BASE_URL为HTTPS地址')
  let model = ''
  // #ifdef APP-PLUS
  const info = uni.getSystemInfoSync()
  model = info.deviceModel || info.model || ''
  // #endif
  return /sdk|emulator|generic|gphone/i.test(model) ? 'http://10.0.2.2:8000' : 'http://127.0.0.1:8000'
}
export function apiBaseUrl() {
  const fallback = defaultApiBaseUrl(), cached = String(uni.getStorageSync('nutrition-api-url') || '')
  if (!cached) return fallback
  // Migrate the old build-time default only; deliberate manual overrides stay intact.
  const legacy = /^(http:\/\/)?(?:127\.0\.0\.1|localhost):8000\/?$/.test(cached)
  if (legacy && !uni.getStorageSync('nutrition-api-url-manual') && fallback !== 'http://127.0.0.1:8000') {
    uni.setStorageSync('nutrition-api-url', fallback)
    return fallback
  }
  try { return normalizeApiUrl(cached) } catch { return fallback }
}
