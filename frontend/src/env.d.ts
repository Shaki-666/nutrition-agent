/// <reference types="@dcloudio/types" />

interface ImportMetaEnv {
  readonly DEV: boolean
  readonly VITE_APP_ENV?: 'local' | 'production'
  readonly VITE_API_BASE_URL?: string
}
interface ImportMeta { readonly env: ImportMetaEnv }
