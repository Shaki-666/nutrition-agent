<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import type { BodyRecordInput, BodyRecordRead, UserRead } from '../../../types/api'
import { api, localDate } from '../../api/nutrition'
import { useSessionStore } from '../../stores/session'
import { friendlyError } from '../../utils/errors'
import { displayAmount } from '../../utils/targetProgress'
import EmptyState from '../../components/EmptyState.vue'
import SectionHeader from '../../components/SectionHeader.vue'

const session = useSessionStore(), rows = ref<BodyRecordRead[]>([]), profile = ref<UserRead|null>(null)
const loading = ref(false), saving = ref(false), error = ref(''), message = ref(''), today = ref(localDate())
const editing = ref<BodyRecordRead|null>(null)
const form = reactive({date:today.value,weight:'',fat:'',sync:false})
const latest = computed(() => rows.value[0])
const change = computed(() => rows.value.length < 2 ? null : Math.round((rows.value[0].weight_kg - rows.value[1].weight_kg)*100)/100)
const identity = () => `${session.userId}|${session.baseUrl}|${session.token}`
const setup = () => uni.switchTab({url:'/pages/profile/index'})
function reset(){editing.value=null;Object.assign(form,{date:today.value,weight:'',fat:'',sync:false})}
async function load(){session.restore();today.value=localDate();if(!session.userId)return;const owner=identity();loading.value=true;error.value='';try{const[p,r]=await Promise.all([api.getUser(session.userId),api.bodyRecords(session.userId)]);if(owner!==identity())return;profile.value=p;rows.value=r}catch(e){error.value=friendlyError(e,'体重记录加载失败')}finally{loading.value=false}}
function dateChanged(e:Event){form.date=(e as CustomEvent<{value:string}>).detail.value;if(form.date!==today.value)form.sync=false}
function syncChanged(e:Event){form.sync=(e as CustomEvent<{value:boolean}>).detail.value}
function edit(row:BodyRecordRead){editing.value=row;Object.assign(form,{date:row.record_date,weight:String(row.weight_kg),fat:row.body_fat_percentage==null?'':String(row.body_fat_percentage),sync:false});message.value='';uni.pageScrollTo({scrollTop:0,duration:200})}
async function save(){
  if(saving.value||loading.value||!session.userId)return
  error.value='';message.value=''
  const weight=Number(form.weight),fat=form.fat.trim()?Number(form.fat):null
  if(!form.weight.trim()||!Number.isFinite(weight)||weight<=0||weight>500){error.value='请输入有效体重：大于0、不超过500kg。';uni.showToast({title:error.value,icon:'none'});return}
  if(fat!=null&&(!Number.isFinite(fat)||fat<0||fat>100)){error.value='体脂率应为0–100%，未知可留空。';uni.showToast({title:error.value,icon:'none'});return}
  const uid=session.userId,owner=identity(),data:BodyRecordInput={record_date:form.date,weight_kg:weight,body_fat_percentage:fat,update_profile:form.sync}
  saving.value=true
  try{
    const receipt=editing.value?await api.updateBodyRecord(uid,editing.value.id,{...data,version:editing.value.version}):await api.createBodyRecord(uid,data)
    if(owner!==identity()){error.value='记录已保存到原档案；当前档案已切换，请重新打开页面。';return}
    if(receipt.profile_updated)session.targetRevision++
    reset();await load();message.value=receipt.profile_updated?'测量已保存；当前体重与营养目标已更新。':'测量已保存；用于计算目标的体重保持原值。'
    uni.showToast({title:'体重已保存',icon:'success'})
  }catch(e){error.value=friendlyError(e,'体重保存失败');uni.showToast({title:error.value,icon:'none'})}
  finally{saving.value=false}
}
function remove(row:BodyRecordRead){if(saving.value)return;uni.showModal({title:'删除这条测量？',content:`${row.record_date} · ${row.weight_kg}kg。不会回滚身体档案或历史饮食。`,success:async result=>{if(!result.confirm)return;saving.value=true;error.value='';try{await api.deleteBodyRecord(session.userId,row.id,row.version);if(editing.value?.id===row.id)reset();await load();message.value='测量已删除，身体档案保持原值。'}catch(e){error.value=friendlyError(e,'删除失败')}finally{saving.value=false}}})}
onShow(()=>void load())
</script>

<template><view class="page weight-page">
  <view class="screen-head"><view><view class="kicker">BODY JOURNAL</view><view class="screen-title">体重记录</view></view></view>
  <EmptyState v-if="!session.userId" title="先建立身体档案" note="完成建档后开始记录测量。" action="开始设置" @action="setup"/>
  <template v-else>
    <view v-if="loading" class="card status-card loading">正在读取体重记录…</view>
    <view v-if="latest" class="card weight-latest"><view class="muted">最近测量 · {{latest.record_date}}</view><view class="weight-metric"><text class="weight-number">{{displayAmount(latest.weight_kg)}}</text><text class="weight-unit">kg</text></view><view v-if="change!=null" class="weight-note">与上条测量相比 {{change>0?'+':''}}{{change}}kg</view></view>
    <view class="card weight-form"><view class="weight-form-title">{{editing?'编辑测量':'记录一次测量'}}</view>
      <view class="field"><text class="label">测量日期 · 北京时间</text><picker mode="date" :value="form.date" :end="today" @change="dateChanged"><view class="input select weight-date">{{form.date}}</view></picker></view>
      <view class="field"><text class="label">体重 kg</text><input v-model="form.weight" class="input weight-input" type="digit" placeholder="请输入本次测量体重"/></view>
      <view class="field"><text class="label">体脂率 %（可选）</text><input v-model="form.fat" class="input weight-fat-input" type="digit" placeholder="未知可留空"/></view>
      <view class="weight-sync"><switch :checked="form.sync" :disabled="form.date!==today" color="#8FA08C" @change="syncChanged"/><text>同时更新当前体重与营养目标</text></view>
      <view class="weight-note">只同步今天的体重，不自动同步体脂。补记旧日期仅保存历史测量。</view>
      <view v-if="profile" class="weight-note">当前用于目标计算：{{profile.current_weight_kg}}kg。每天一条测量，已有日期请编辑。</view>
      <view v-if="error" class="weight-error" role="alert">{{error}}</view><view v-if="message" class="weight-message" role="status">{{message}}</view>
      <button class="button weight-save" :disabled="saving||loading" @click="save">{{saving?'正在保存…':editing?'保存修改':'保存体重记录'}}</button>
      <button v-if="editing" class="button secondary weight-cancel" :disabled="saving" @click="reset">取消编辑</button>
    </view>
    <SectionHeader title="测量历史" action="刷新" @action="load"/>
    <EmptyState v-if="!rows.length&&!loading" title="还没有测量记录" note="身体档案中的体重不会被当作历史测量。记录你的第一次测量吧。"/>
    <view v-for="row in rows" :key="row.id" class="card weight-history"><view class="weight-history-heading"><text>{{row.record_date}}</text><view class="weight-history-value">{{row.weight_kg}}<text class="weight-unit">kg</text></view></view><view class="weight-note">体脂率：{{row.body_fat_percentage==null?'未知':row.body_fat_percentage+'%'}}</view><view class="weight-actions"><button class="button secondary" :disabled="saving" @click="edit(row)">编辑</button><button class="button secondary" :disabled="saving" @click="remove(row)">删除</button></view></view>
    <view class="weight-note">显示最近365条测量。删除测量不会回滚用于计算目标的体重，也不会改动饮食记录。</view>
  </template>
</view></template>

<style scoped>
.weight-metric{display:flex;align-items:baseline;white-space:nowrap;margin:12px 0}.weight-number{font-size:32px;font-weight:700}.weight-unit{font-size:16px;color:var(--ink-soft);margin-left:6px}.weight-form-title{font-size:20px;font-weight:700;margin-bottom:16px}.weight-sync{display:flex;align-items:center;font-size:15px}.weight-sync>text{margin-left:8px}.weight-note{font-size:13px;color:var(--ink-soft);line-height:1.6;margin-top:8px}.weight-save,.weight-cancel{margin-top:16px}.weight-error,.weight-message{margin:12px 0;font-size:15px}.weight-error{color:var(--danger)}.weight-message{color:#526b55}.weight-history-heading{display:flex;align-items:baseline;justify-content:space-between}.weight-history-value{white-space:nowrap;font-size:20px;font-weight:700}.weight-actions{display:flex;margin-top:12px}.weight-actions>.button{flex:1;margin:0}.weight-actions>.button+.button{margin-left:12px}
</style>
