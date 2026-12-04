<script setup lang="ts">
import {reactive,ref,computed} from 'vue'
import {onShow} from '@dcloudio/uni-app'
import type {UserCreate,PersonalTargetRead} from '../../../types/api'
import {api} from '../../api/nutrition'
import SectionHeader from '../../components/SectionHeader.vue'
import ShakiHead from '../../components/ShakiHead.vue'
import FeatureEntrances from '../../components/FeatureEntrances.vue'
import DayTargetCards from '../../components/DayTargetCards.vue'
import PersonalTargetNote from '../../components/PersonalTargetNote.vue'
import ConnectionSettings from '../../components/ConnectionSettings.vue'
import {useSessionStore} from '../../stores/session'
import {useAgentStore} from '../../stores/agent'
import {friendlyError} from '../../utils/errors'
import {ApiError} from '../../api/client'
const session=useSessionStore(),agent=useAgentStore(),message=ref(''),loading=ref(false),saving=ref(false),showAdvanced=ref(false),saveError=ref('')
const onboarding=computed(()=>!session.userId&&!session.hasLocalIdentity),step=ref(1),testing=computed(()=>session.connectionStatus==='checking')
const steps=['身体信息','健身目标','活动情况','生成方案']
const trainingDays=ref(session.nTrain),contextNote=ref(''),targets=ref<PersonalTargetRead|null>(null)
const sexOptions=['male','female'] as const,sexLabels=['男','女'],activityOptions=['sedentary','light','moderate','active','very_active'] as const,activityLabels=['久坐','轻度活动','中等活动','较高活动','非常活跃']
const goals=[{value:'fat_loss',label:'减脂',note:'减少体脂'},{value:'muscle_gain',label:'增肌',note:'支持肌肉增长'},{value:'maintain',label:'维持体重',note:'保持当前状态'}]
const form=reactive({sex:'',age:'',height:'',weight:'',bodyFat:'',goal:'',activity:''})
function body():UserCreate{return {sex:form.sex as UserCreate['sex'],age:Number(form.age),height_cm:Number(form.height),current_weight_kg:Number(form.weight),body_fat_percentage:form.bodyFat.trim()?Number(form.bodyFat):null,goal:form.goal as UserCreate['goal'],activity_level:form.activity as UserCreate['activity_level']}}
async function load(){session.restore();trainingDays.value=session.nTrain;message.value='';targets.value=null;if(!session.userId)return;loading.value=true;try{const recovered=await session.recover(true),user=session.profile;if(user)Object.assign(form,{sex:user.sex,age:String(user.age),height:String(user.height_cm),weight:String(user.current_weight_kg),bodyFat:user.body_fat_percentage==null?'':String(user.body_fat_percentage),goal:user.goal,activity:user.activity_level});if(!recovered){message.value=session.recoveryError+(user?' 以下为上次确认的本机缓存，服务器尚未验证。':'');showAdvanced.value=true;return}targets.value=await api.userTargets(session.userId,session.nTrain)}catch(e){message.value=friendlyError(e,'身体资料或目标加载失败')}finally{loading.value=false}}
function reportSaveError(text:string){
  saveError.value=text
  message.value=text
  uni.showToast({title:text,icon:'none',duration:4000})
}
function validateProfile(stage=0){
  if((stage===0||stage===2)&&!form.goal)return '请选择减脂、增肌或维持体重。'
  if((stage===0||stage===1)&&!form.sex)return '请选择计算所需的性别参数。'
  if((stage===0||stage===3)&&!form.activity)return '请选择活动水平。'
  if((stage===0||stage===1)&&(!form.age.trim()||!Number.isInteger(Number(form.age))||Number(form.age)<18||Number(form.age)>100))return '年龄应为18–100岁的整数。'
  if((stage===0||stage===1)&&(!form.height.trim()||!Number.isFinite(Number(form.height))||Number(form.height)<=0||Number(form.height)>300))return '身高应大于0且不超过300cm。'
  if((stage===0||stage===1)&&(!form.weight.trim()||!Number.isFinite(Number(form.weight))||Number(form.weight)<=0||Number(form.weight)>500))return '体重应大于0且不超过500kg。'
  if((stage===0||stage===1)&&(form.bodyFat.trim()&&(!Number.isFinite(Number(form.bodyFat))||Number(form.bodyFat)<0||Number(form.bodyFat)>100)))return '体脂率应为0–100%，未知可留空。'
  if((stage===0||stage===3)&&(!Number.isInteger(trainingDays.value)||trainingDays.value<0||trainingDays.value>7))return '训练天数应为0–7。'
  return ''
}
function nextStep(){
  if(saving.value||testing.value)return
  saveError.value='';message.value=''
  const invalid=validateProfile(step.value)
  if(invalid){reportSaveError(invalid);return}
  step.value=Math.min(4,step.value+1)
  uni.pageScrollTo({scrollTop:0,duration:200})
}
function previousStep(){if(!saving.value){step.value=Math.max(1,step.value-1);saveError.value=''}}
async function save(){
  if(saving.value||loading.value)return
  if(session.hasLocalIdentity&&!session.userId){reportSaveError('本机用户编号无法读取，请核对连接或明确初始化本机后再建档。');return}
  saveError.value='';message.value=''
  const invalid=validateProfile()
  if(invalid){reportSaveError(invalid);return}
  if(!String(uni.getStorageSync('nutrition-api-token')||'').trim()){
    showAdvanced.value=true
    reportSaveError('尚未配置个人Token，请在下方连接设置保存并测试。身体信息已保留。')
    return
  }
  const firstUse=onboarding.value
  saving.value=true
  try{
    await api.targets({...body(),n_train:trainingDays.value})
    const profile=session.userId?await api.updateUser(session.userId,body()):await api.createUser(body())
    session.useProfile(profile,trainingDays.value);targets.value=null;agent.clearNavigation();contextNote.value=''
    message.value='身体档案和健身目标已保存到后端；训练天数已按当前用户保存到本机。'
    try{targets.value=await api.userTargets(profile.id,trainingDays.value)}catch{message.value='档案已保存，目标刷新暂时失败，请回首页重试。'}
    uni.showToast({title:firstUse?'营养方案已生成':'档案与目标已更新',icon:'success'})
    if(firstUse){uni.showTabBar({animation:false});uni.switchTab({url:'/pages/index/index'})}
  }catch(e){
    if(e instanceof ApiError&&(e.status===401||e.status===403||e.status===0))showAdvanced.value=true
    reportSaveError(friendlyError(e,'保存失败'))
  }finally{saving.value=false}
}
async function saveTraining(){if(!session.userId||saving.value)return;if(!Number.isInteger(trainingDays.value)||trainingDays.value<0||trainingDays.value>7){message.value='训练天数应为0–7';return}saving.value=true;try{const profile=await api.getUser(session.userId);const calculated=await api.userTargets(session.userId,trainingDays.value);session.nTrain=trainingDays.value;session.save();session.targetRevision++;targets.value=calculated;agent.clearNavigation();contextNote.value='';message.value='训练天数与两套目标已更新。训练天数只存本机，未写入服务器训练计划。'}catch(e){message.value=friendlyError(e,'训练目标更新失败')}finally{saving.value=false}}
function connectionReady(){saveError.value='';message.value='连接已恢复，可以继续。';if(!onboarding.value)void load()}
function initializeDevice(){
  if(saving.value||testing.value||agent.busy)return
  uni.showModal({title:'初始化应用数据',content:'初始化只清除当前设备缓存，不删除云端数据。当前服务器是本机PostgreSQL，身体档案、食品与饮食记录均保留；本机Token需重新配置。',confirmText:'确认初始化',success:async response=>{if(!response.confirm)return;agent.clearCapture();agent.sheetOpen=false;session.resetDevice();await agent.restore(true);uni.hideTabBar({animation:false});uni.reLaunch({url:'/pages/index/index'})}})
}
function chooseSex(){uni.showActionSheet({itemList:sexLabels,success:r=>{form.sex=sexOptions[r.tapIndex]}})}
function chooseActivity(){uni.showActionSheet({itemList:activityLabels,success:r=>{form.activity=activityOptions[r.tapIndex]}})}
function changeTrainingDays(e:Event){trainingDays.value=Number((e as CustomEvent<{value:number}>).detail.value)}
const go=(url:string)=>uni.navigateTo({url})
onShow(async()=>{await load();try{const context=await agent.navigationContext();if(!context||!['profile','settings'].includes(context.card.target))return;const card=context.card;contextNote.value=card.description;if(card.height_cm!=null)form.height=String(card.height_cm);if(card.weight_kg!=null)form.weight=String(card.weight_kg);if(card.n_train!=null)trainingDays.value=card.n_train}catch(e){message.value=friendlyError(e,'Shaki 表单上下文恢复失败')}})
</script>
<template><view class="page">
  <view class="profile-welcome"><view><view class="kicker">MY NUTRITION</view><view class="screen-title">{{session.userId?'我的':'建立营养档案'}}</view><view class="muted">从身体资料和你的目标开始。</view></view><ShakiHead state="encourage" :size="130"/></view>
  <view v-if="loading" class="card status-card loading"><view class="status-dot"/>正在读取身体资料与目标…</view><view v-if="message" class="card status-card" role="status">{{message}}</view>
  <view v-if="contextNote" class="card context-note">来自 Shaki 的待核对设置，尚未保存。<view>{{contextNote}}</view></view>
  <view v-if="onboarding" class="onboarding-steps"><view v-for="(label,index) in steps" :key="label" :class="{active:step===index+1,done:step>index+1}"><text>{{index+1}}</text><view>{{label}}</view></view></view>
  <template v-if="!onboarding||step===2"><SectionHeader title="你目前的健身目标是什么？"/>
  <view class="goal-options"><view v-for="goal in goals" :key="goal.value" class="goal-option" :class="{chosen:form.goal===goal.value}" :data-goal="goal.value" @click="!saving&&(form.goal=goal.value)"><view class="goal-label">{{goal.label}}</view><view class="goal-note">{{goal.note}}</view><text class="goal-check">{{form.goal===goal.value?'✓':'○'}}</text></view></view>
  </template>
  <SectionHeader v-if="!onboarding||step===1||step===3" :title="onboarding&&step===3?'你的活动情况':'身体资料'"/>
  <view class="card profile-form" v-if="!onboarding||step===1||step===3"><view class="grid" v-if="!onboarding||step===1"><view class="field"><text class="label">计算所需的性别参数</text><view class="select profile-sex" @click="chooseSex">{{sexLabels[sexOptions.indexOf(form.sex as any)]||'请选择'}}</view></view><view class="field"><text class="label">年龄</text><input v-model="form.age" class="input profile-age" type="number" placeholder="18–100岁"/></view><view class="field"><text class="label">身高 cm</text><input v-model="form.height" class="input profile-height" type="digit" placeholder="请输入身高"/></view><view class="field"><text class="label">体重 kg</text><input v-model="form.weight" class="input profile-weight" type="digit" placeholder="请输入体重"/></view></view><view class="field" v-if="!onboarding||step===1"><text class="label">体脂率 %（可选）</text><input v-model="form.bodyFat" class="input" type="digit" placeholder="未知可留空"/></view><view class="field" v-if="!onboarding||step===3"><text class="label">活动水平</text><view class="select profile-activity" @click="chooseActivity">{{activityLabels[activityOptions.indexOf(form.activity as any)]||'请选择'}}</view></view><view class="field" v-if="!onboarding||step===3"><text class="label">每周训练天数 · {{trainingDays}}天</text><slider :value="trainingDays" :min="0" :max="7" :step="1" show-value activeColor="#8FA08C" @change="changeTrainingDays"/></view><view class="target-reminder" v-if="!onboarding||step===3">健身目标与身体资料保存到后端。训练天数按用户保存于本机，用于计算两套目标，不决定今天的类型。</view><view v-if="saveError&&!onboarding" class="profile-save-error" role="alert">{{saveError}}</view><button v-if="!onboarding" class="button profile-save" :disabled="saving||loading" @click="save">{{saving?'保存并计算中…':session.userId?'确认更新档案与目标':'建立我的营养档案'}}</button><button v-if="session.userId" class="button secondary training-save" :disabled="saving||loading" @click="saveTraining">仅确认本机训练天数</button></view>
  <view v-if="onboarding&&step===4" class="card onboarding-summary">
    <view class="meal-title">准备好生成你的营养方案</view>
    <view class="summary-line">{{form.age}}岁 · {{sexLabels[sexOptions.indexOf(form.sex as any)]}} · {{form.height}}cm · {{form.weight}}kg</view>
    <view class="summary-line">{{goals.find(g=>g.value===form.goal)?.label}} · {{activityLabels[activityOptions.indexOf(form.activity as any)]}} · 每周训练{{trainingDays}}天</view>
    <view class="muted">由现有 Nutrition Engine v1 计算。今天是否训练仍由你选择，不会自动判断。</view>
  </view>
  <view v-if="onboarding" class="onboarding-controls">
    <view v-if="saving" class="card status-card loading"><view class="status-dot"/>正在生成你的专属营养计划…</view>
    <view v-if="saveError" class="profile-save-error" role="alert">{{saveError}}</view>
    <button v-if="step<4" class="button onboarding-next" :disabled="saving||testing" @click="nextStep">下一步</button>
    <button v-else class="button profile-save" :disabled="saving||testing" @click="save">{{saving?'正在生成你的专属营养计划…':'生成我的营养方案'}}</button>
    <button v-if="step>1" class="button secondary onboarding-back" :disabled="saving" @click="previousStep">上一步</button>
  </view>
  <template v-if="!onboarding">
  <view v-if="targets"><SectionHeader title="已确认档案的营养目标"/><DayTargetCards :targets="targets"/><PersonalTargetNote :targets="targets"/><view class="target-reminder">由 Nutrition Engine {{targets.calculation_version}} 计算。上方未保存的修改不会改变目标或历史饮食。</view></view>
  <SectionHeader title="体重记录"/><view class="card weight-entry" @click="go('/pages/weight/index')"><view class="row"><view><view class="meal-title">记录体重</view><view class="muted">按日期保存测量，按需同步当前体重。</view></view><text class="link">记录 →</text></view></view>
  <SectionHeader title="个人饮食"/><view class="card" @click="go('/pages/planning/index')"><view class="row"><view><view class="meal-title">健康设置与饮食偏好</view><view class="muted">钠追踪、过敏核对、食用预算与模板管理</view></view><text class="link">管理 →</text></view></view>
  <SectionHeader title="数据与备份"/><view class="card"><view class="row"><view><view class="meal-title">PostgreSQL 本地数据</view><view class="muted">历史饮食、食品和常用份量保存在本机数据库。</view></view><view class="tag">本地</view></view><view class="divider"/><view class="muted">备份与恢复通过项目脚本执行，应用不会提示尚未完成的备份。</view></view>
  <FeatureEntrances @pantry="go('/pages/pantry/index')" @shaki="go('/pages/ai/index')"/>
  </template>
  <SectionHeader title="开发者设置"/><view class="card"><view class="advanced-toggle" @click="showAdvanced=!showAdvanced"><text>开发者连接设置</text><text>{{showAdvanced?'收起':'展开'}}⌄</text></view><view v-if="showAdvanced" class="advanced-body"><view class="divider"/><view class="field"><text class="label">AI接口：DeepSeek官方API</text><view class="muted">仅由FastAPI后端调用，Key不保存在App中。</view></view><ConnectionSettings :disabled="saving||loading||agent.busy" @connected="connectionReady"/><view class="divider"/><button class="button danger initialize-device" :disabled="saving||testing||agent.busy" @click="initializeDevice">初始化应用数据</button></view></view>
</view></template>
<style scoped>.onboarding-steps{display:flex;margin:12px 0 24px}.onboarding-steps>view{flex:1;min-width:0;text-align:center;font-size:13px;color:var(--ink-soft)}.onboarding-steps text{display:inline-block;border:1px solid var(--line);border-radius:50%;width:24px;height:24px;line-height:24px;margin-bottom:6px}.onboarding-steps .active{color:#976c65;font-weight:700}.onboarding-steps .active text{background:var(--blush-soft);border-color:#d9a9a0}.onboarding-steps .done{color:var(--sage)}.onboarding-controls{margin:16px 0}.onboarding-back{margin-top:12px}.summary-line{font-size:16px;margin:16px 0;line-height:1.6}.connection-card .muted{font-size:13px;line-height:1.6;margin:8px 0}.connection-card .field{margin-top:12px}.profile-save-error{margin:12px 0;color:var(--warning,#a35837);font-size:15px;line-height:1.6}.profile-welcome{display:flex;align-items:center;justify-content:space-between;min-height:170rpx;padding:18rpx 8rpx}.profile-welcome .muted{margin-top:12rpx}.goal-options{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14rpx}.goal-option{position:relative;background:white;border:1px solid var(--line);border-radius:var(--radius-md);padding:22rpx 18rpx}.goal-option.chosen{background:var(--blush-soft);border-color:#d9a9a0}.goal-label{font-size: var(--font-body);font-weight:700;white-space:nowrap}.goal-note{font-size: var(--font-aux);color:var(--ink-soft);margin-top:8rpx}.goal-check{display:block;margin-top:18rpx;color:#ac8179;font-size:25rpx}.target-reminder{margin:20rpx 0;padding:18rpx;border-radius:var(--radius-sm);background:var(--coffee-soft);color:#735f51;font-size: var(--font-aux);line-height:1.6}.training-save{margin-top:14rpx}.quick-icon.ai{font-size:18rpx}.advanced-body .button{margin-top:20rpx}</style>
