<script setup lang="ts">
import {ref,computed} from 'vue'
import {useSessionStore} from '../stores/session'
import {applicationEnvironment} from '../api/runtime'
import {friendlyError} from '../utils/errors'
const emit=defineEmits<{connected:[]}>(),session=useSessionStore()
const props=defineProps<{disabled?:boolean}>()
const url=ref(session.baseUrl),token=ref(session.token),manual=ref(false),error=ref('')
const labels={unknown:'尚未检查',checking:'正在连接',connected:'已连接',service_unavailable:'服务不可用',network_unreachable:'网络不可达',token_error:'Token错误'}
const status=computed(()=>labels[session.connectionStatus])
async function test(){if(props.disabled||session.connectionStatus==='checking')return;error.value='';try{session.configureConnection(url.value,token.value);if(await session.checkConnection()){emit('connected');uni.showToast({title:'已连接',icon:'success'})}}catch(cause){error.value=friendlyError(cause)}}
</script>
<template><view class="connection-settings">
  <view class="connection-status" role="status">{{status}}</view>
  <view class="muted connection-current">当前API地址：{{session.baseUrl}}</view>
  <view class="muted">{{applicationEnvironment()==='production'?'HTTPS远程API':'本地模式：模拟器连接宿主机；真机通过USB 8000转发连接电脑。重接USB或电脑重启后需恢复转发。'}}</view>
  <view class="field"><text class="label">个人Token · 不填写DeepSeek Key</text><input v-model="token" class="input connection-token" password :disabled="disabled"/></view>
  <view class="link connection-manual" @click="manual=!manual">{{manual?'收起手动地址':'高级：手动修改API地址'}}</view>
  <view v-if="manual" class="field"><text class="label">API Base URL</text><input v-model="url" class="input connection-url" :disabled="disabled"/></view>
  <view v-if="error||session.connectionError" class="connection-error" role="alert">{{error||session.connectionError}}</view>
  <button class="button secondary connection-test" :disabled="disabled||session.connectionStatus==='checking'" @click="test">{{session.connectionStatus==='checking'?'正在连接…':'保存并测试连接'}}</button>
  <view class="muted">Token仅保存于当前设备，不进入代码和安装包。AI接口由FastAPI后端调用。</view>
</view></template>
<style scoped>.connection-settings{font-size:15px;line-height:1.6}.connection-status{font-weight:700;margin-bottom:8px}.connection-current{overflow-wrap:anywhere;margin-bottom:8px}.field{margin-top:12px}.connection-manual{margin:12px 0;font-size:13px}.connection-error{color:var(--warning);margin:12px 0}.connection-test{margin:12px 0}.muted{font-size:13px}</style>
