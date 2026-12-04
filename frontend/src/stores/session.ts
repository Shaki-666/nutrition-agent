import { defineStore } from 'pinia'
import type { UserRead, PreferencesRead } from '../../types/api'
import { defaultApiBaseUrl, apiBaseUrl, normalizeApiUrl } from '../api/runtime'
import { api } from '../api/nutrition'
import { planningApi } from '../api/planning'
import { ApiError } from '../api/client'
import { connectionFailure, friendlyError } from '../utils/errors'

const API_URL = 'nutrition-api-url'
const API_TOKEN = 'nutrition-api-token'
const USER_ID = 'nutrition-user-id'
const N_TRAIN = 'nutrition-training-days'
let recovery: { identity: string; promise: Promise<boolean> } | null = null
function storedNumber(value: unknown) {
  if(typeof value==='string'&&value.startsWith('{')){try{value=JSON.parse(value).data}catch{return NaN}}
  return typeof value==='number'||typeof value==='string'?Number(value):NaN
}

export const useSessionStore = defineStore('session', {
  state: () => ({
    baseUrl: defaultApiBaseUrl(),
    token: '',
    userId: 0,
    nTrain: 3,
    profile: null as UserRead | null,
    targetRevision: 0,
    preferences: null as PreferencesRead | null,
    bootState: 'idle' as 'idle'|'restoring'|'new'|'ready'|'unavailable'|'missing',
    connectionStatus: 'unknown' as 'unknown'|'checking'|'connected'|'service_unavailable'|'network_unreachable'|'token_error',
    recoveryError: '',
    connectionError: '',
    hasLocalIdentity: false,
  }),
  actions: {
    restore() {
      const oldIdentity=`${this.userId}|${this.baseUrl}`
      this.baseUrl = apiBaseUrl()
      this.token = uni.getStorageSync(API_TOKEN) || ''
      const raw=uni.getStorageSync(USER_ID)
      const id=storedNumber(raw)
      this.hasLocalIdentity=raw!==''&&raw!=null&&id!==0
      this.userId=Number.isSafeInteger(id)&&id>0?id:0
      let trainingDays = uni.getStorageSync(`${N_TRAIN}-${this.userId}`)
      if((trainingDays===''||trainingDays==null)&&this.userId){
        const oldOwner=Number(uni.getStorageSync(`${N_TRAIN}-owner`)||this.userId)
        if(oldOwner===this.userId){trainingDays=uni.getStorageSync(N_TRAIN);if(trainingDays!==''&&trainingDays!=null){uni.setStorageSync(`${N_TRAIN}-${this.userId}`,trainingDays);uni.setStorageSync(`${N_TRAIN}-owner`,this.userId)}}
      }
      const days=storedNumber(trainingDays)
      this.nTrain = trainingDays !== '' && trainingDays != null && Number.isInteger(days)&&days>=0&&days<=7 ? days : 3
      if(oldIdentity!==`${this.userId}|${this.baseUrl}`){this.profile=null;this.preferences=null;this.bootState='idle'}
      if(!this.profile&&this.userId){const cached=uni.getStorageSync(this.profileKey());if(cached?.id===this.userId)this.profile=cached}
    },
    profileKey(){return `nutrition-profile-${this.userId}-${encodeURIComponent(this.baseUrl)}`},
    save() {
      uni.setStorageSync(USER_ID, this.userId)
      uni.setStorageSync(N_TRAIN, this.nTrain)
      uni.setStorageSync(`${N_TRAIN}-owner`,this.userId)
      if(this.userId)uni.setStorageSync(`${N_TRAIN}-${this.userId}`,this.nTrain)
      if(this.profile&&this.profile.id===this.userId)uni.setStorageSync(this.profileKey(),this.profile)
    },
    configureConnection(url:string,token:string){
      const normalized=normalizeApiUrl(url)
      if(normalized!==this.baseUrl){this.profile=null;this.preferences=null}
      this.baseUrl=normalized;this.token=token.trim()
      uni.setStorageSync(API_URL,this.baseUrl);uni.setStorageSync(API_TOKEN,this.token)
      uni.setStorageSync('nutrition-api-url-manual',this.baseUrl!==defaultApiBaseUrl())
      this.bootState='idle';this.connectionStatus='unknown'
    },
    async checkConnection(){
      this.restore();this.connectionStatus='checking';this.connectionError=''
      try{const health=await api.health();if(health.service!=='ok'||health.database!=='ok')throw new ApiError(503,'FastAPI已响应，但数据库不可用')
        this.connectionStatus='connected';return true
      }catch(cause){this.connectionStatus=connectionFailure(cause);this.connectionError=friendlyError(cause,'连接失败');return false}
    },
    recover(force=false):Promise<boolean>{
      this.restore()
      if(!this.userId){this.bootState=this.hasLocalIdentity?'missing':'new';this.recoveryError=this.hasLocalIdentity?'本机用户编号无法读取，请核对连接或初始化本机；不会自动建立新用户。':'';return Promise.resolve(false)}
      const identity=`${this.userId}|${this.baseUrl}|${this.token}`
      if(recovery?.identity===identity)return recovery.promise
      if(this.bootState==='ready'&&this.preferences&&!force)return Promise.resolve(true)
      this.bootState='restoring';this.recoveryError=''
      const uid=this.userId
      const current=()=>`${this.userId}|${apiBaseUrl()}|${String(uni.getStorageSync(API_TOKEN)||'')}`===identity
      const promise=(async()=>{
        try{
          const profile=await api.getUser(uid),preferences=await planningApi.preferences(uid)
          if(!current())return false
          this.profile=profile;this.preferences=preferences;this.save();this.hasLocalIdentity=true
          this.bootState='ready';this.connectionStatus='connected';this.connectionError='';return true
        }catch(cause){
          if(!current())return false
          this.bootState=cause instanceof ApiError&&cause.status===404?'missing':'unavailable'
          this.recoveryError=this.bootState==='missing'?'当前API未找到这份档案，请核对原后端与地址，或明确初始化本机。':friendlyError(cause,'档案恢复失败，可重试')
          this.connectionStatus=this.bootState==='missing'?'connected':connectionFailure(cause);this.connectionError=this.recoveryError
          // Keep identity and last confirmed cache on auth/network/404 failures.
          return false
        }finally{if(recovery?.identity===identity)recovery=null}
      })()
      recovery={identity,promise};return promise
    },
    resetDevice(){
      const keys=uni.getStorageInfoSync().keys
      for(const key of keys)if(key.startsWith('nutrition-'))uni.removeStorageSync(key)
      recovery=null;this.$reset();this.bootState='new'
    },
    useProfile(profile: UserRead, trainingDays?:number) {
      this.profile = profile
      this.userId = profile.id
      this.nTrain=trainingDays??this.nTrain
      this.save()
      this.hasLocalIdentity=true;this.bootState='ready'
      this.targetRevision++
    },
  },
})
