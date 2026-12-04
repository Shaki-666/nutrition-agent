<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { onShow, onBackPress, onHide } from '@dcloudio/uni-app'
import type { MealRead, SummaryRead, PersonalTargetRead } from '../../../types/api'
import { api, localDate } from '../../api/nutrition'
import EmptyState from '../../components/EmptyState.vue'
import MealCard from '../../components/MealCard.vue'
import SectionHeader from '../../components/SectionHeader.vue'
import DayTargetCards from '../../components/DayTargetCards.vue'
import DailyTargetProgress from '../../components/DailyTargetProgress.vue'
import DailyDashboard from '../../components/DailyDashboard.vue'
import PersonalTargetNote from '../../components/PersonalTargetNote.vue'
import ShakiHead from '../../components/ShakiHead.vue'
import AgentPanel from '../../components/AgentPanel.vue'
import { useAgentStore } from '../../stores/agent'
import { useSessionStore } from '../../stores/session'
import { friendlyError } from '../../utils/errors'

const session=useSessionStore(), summary=ref<SummaryRead|null>(null), targets=ref<PersonalTargetRead|null>(null), meals=ref<MealRead[]>([])
const agent=useAgentStore(),statusTop=uni.getSystemInfoSync().statusBarHeight||0,keyboardHeight=ref(0)
if(typeof uni.onKeyboardHeightChange==='function')uni.onKeyboardHeightChange(event=>{keyboardHeight.value=event.height})
const error=ref(''), loading=ref(false), date=ref(localDate()),dayType=ref<'training'|'rest'|null>(null),choosingDay=ref(false)
const dayLabel=computed(()=>{const today=new Date(`${date.value}T00:00:00Z`);return `${today.getUTCMonth()+1}月${today.getUTCDate()}日 · ${['周日','周一','周二','周三','周四','周五','周六'][today.getUTCDay()]}`})
const choiceKey=()=>`nutrition-day-type-${session.userId}-${date.value}`
let displayedIdentity='',loadRevision=0,dateTimer:ReturnType<typeof setInterval>|undefined
function restoreDay(){const choice=uni.getStorageSync(choiceKey());dayType.value=choice==='training'||choice==='rest'?choice:null;choosingDay.value=false}
function selectDay(choice:'training'|'rest'){if(!session.userId||!targets.value)return;dayType.value=choice;uni.setStorageSync(choiceKey(),choice);choosingDay.value=false}
const format=(value:number|null|undefined,unit='')=>value==null?'未知':`${value}${unit}`
const hasMissing=computed(()=>Boolean(summary.value?.incomplete_fields.some(field=>field!=='cost_cny'&&field!=='sodium_mg')))
async function load(){const revision=++loadRevision;session.restore();date.value=localDate();restoreDay();const uid=session.userId,nTrain=session.nTrain,identity=`${uid}|${session.baseUrl}|${date.value}|${nTrain}`;if(displayedIdentity!==identity){summary.value=null;targets.value=null;meals.value=[];displayedIdentity=identity}error.value='';if(!uid){await session.recover();uni.hideTabBar({animation:false});loading.value=false;return}loading.value=true;try{if(!await session.recover())return;uni.showTabBar({animation:false});const[daily,dayTargets,dayMeals]=await Promise.all([api.daily(uid,date.value),api.userTargets(uid,nTrain),api.meals(uid,date.value)]);if(revision!==loadRevision||session.userId!==uid)return;summary.value=daily;targets.value=dayTargets;meals.value=dayMeals}catch(cause){if(revision===loadRevision)error.value=friendlyError(cause,'今日数据加载失败')}finally{if(revision===loadRevision)loading.value=false}}
const go=(url:string,tab=false)=>tab?uni.switchTab({url}):uni.navigateTo({url})
onShow(()=>{void load();if(dateTimer)clearInterval(dateTimer);dateTimer=setInterval(()=>{if(localDate()!==date.value)void load()},60000)})
onShow(()=>agent.restore())
onHide(()=>{keyboardHeight.value=0;if(dateTimer){clearInterval(dateTimer);dateTimer=undefined}})
onBackPress(()=>{if(agent.sheetOpen){agent.sheetOpen=false;uni.hideKeyboard();return true}return false})
watch(()=>agent.changes,()=>{void load()})
watch(()=>session.targetRevision,()=>{void load()})
function closeSheet(){agent.sheetOpen=false;uni.hideKeyboard();keyboardHeight.value=0}
function longChat(){closeSheet();go('/pages/ai/index')}
</script>
<template><view class="page" :style="{paddingTop:`calc(26rpx + ${statusTop}px)`}">
  <view v-if="statusTop>0" class="status-safe-cover" :style="{height:statusTop+'px'}"/>
  <view v-if="session.userId" class="screen-head"><view><view class="kicker">{{dayLabel}}</view><view class="screen-title">好好吃饭</view></view><view class="head-action" @click="go('/pages/profile/index',true)">我</view></view>
  <view v-if="session.bootState==='ready'" class="shaki-shortcut"><view class="shortcut-heading"><ShakiHead :state="agent.busy?'thinking':'default'" :size="90"/><view><view class="welcome-label">SHAKI · 你的智能入口</view><view class="shortcut-greeting">今天也照顾好自己</view></view><text class="shortcut-expand link" @click="agent.open()">{{agent.pending?'待确认':'聊一聊'}}</text></view><view class="shortcut-input" @click="agent.open()"><text>{{agent.text||'吃了什么？想查询或修改什么？'}}</text><view class="shortcut-send">↑</view></view><view class="shortcut-prompts"><text @click="agent.open('今天午饭吃了200g米饭和两个鸡蛋。')">记午饭</text><text @click="agent.open('今天晚餐吃什么？')">安排晚餐</text><text @click="agent.open('我要新增一个食品')">添加食品</text></view></view>
  <view v-if="loading" class="card status-card loading"><view class="status-dot"/>正在读取今天的数据…</view>
  <view v-if="error" class="card status-card error"><view class="status-dot"/><view style="flex:1">{{error}}</view><text class="link" @click="load">重试</text></view>
  <view v-if="session.bootState==='unavailable'||session.bootState==='missing'" class="card recovery-card"><view class="meal-title">暂时无法恢复档案</view><view class="muted">{{session.recoveryError}}</view><view class="muted">本机身份仍保留，不会自动新建用户或删除服务器数据。</view><button class="button" @click="session.recover(true).then(load)">重新恢复</button><button class="button secondary" @click="go('/pages/profile/index',true)">打开连接设置</button></view>
  <view v-if="session.bootState==='new'" class="card first-use-home">
    <ShakiHead state="encourage" :size="170"/>
    <view class="first-use-title">欢迎使用 <text>Nutrition Agent</text></view>
    <view class="first-use-note">先完成身体档案<view>生成你的专属营养计划</view></view>
    <button class="button first-use-start" @click="go('/pages/profile/index',true)">开始建立身体档案</button>
  </view>
  <view v-else-if="session.bootState==='ready'">
    <SectionHeader title="今日概览" action="查看记录" @action="go('/pages/meals/index',true)"/>
    <view class="card energy-card"><view class="eyebrow">今日已摄入</view><view class="energy-main"><text class="energy-number">{{summary?.energy_kcal??'—'}}</text><text class="energy-unit">{{summary?.energy_kcal===null?'热量未知':'kcal'}}</text></view><view v-if="hasMissing" class="missing-note">部分营养数据缺失，未按 0 计入</view><view class="cost-strip"><view><view class="cost-label">饮食分摊成本</view><view class="cost-value" :class="{missing:summary?.cost_cny===null}">{{format(summary?.cost_cny,' 元')}}</view></view><view><view class="cost-label">今日购买支出</view><view class="cost-value">{{format(summary?.purchase_spend_cny,' 元')}}</view></view></view></view>
    <template v-if="targets">
      <SectionHeader :title="!dayType||choosingDay?'请选择今天类型':'今日目标与进度'"/>
      <template v-if="!dayType||choosingDay"><DayTargetCards :targets="targets" :selected="dayType" selectable @select="selectDay"/><view class="target-note">由你选择，按当前资料与日期保存在本机。</view></template>
      <template v-else><DailyTargetProgress :targets="targets" :summary="summary" :goal="session.profile?.goal" :day="dayType" selected standalone @change-type="choosingDay=true"/><view class="target-note">按今日目标估算，不代表实际脂肪变化。{{hasMissing?'缺失营养保持未知。':''}}</view></template>
    </template>
    <PersonalTargetNote v-if="targets" :targets="targets"/>
    <DailyDashboard v-if="summary && targets" :summary="summary" :targets="targets" :day="dayType"/>
    <SectionHeader title="今日饮食" action="＋ 快捷记录" @action="go('/pages/foods/search',true)"/>
    <EmptyState v-if="!meals.length" title="今天还没有记录" note="认真吃的第一口，也值得被看见。" action="去记一餐" @action="go('/pages/foods/search',true)"/>
    <MealCard v-for="meal in meals.slice(0,3)" :key="meal.id" :meal="meal"/>
  </view>
  <view v-if="agent.sheetOpen" class="agent-overlay" @click.self="closeSheet"><view class="agent-sheet" :style="{height:`min(82vh, calc(100vh - ${statusTop}px - 12px))`,bottom:`${keyboardHeight}px`,maxHeight:`calc(100vh - ${statusTop}px - ${keyboardHeight}px - 12px)`}"><view class="sheet-handle"/><view class="sheet-heading"><ShakiHead state="ai" :size="65"/><text class="sheet-title">Shaki 操作卡片</text><text class="link" @click="longChat">完整对话</text><view class="sheet-close" @click="closeSheet">×</view></view><view class="sheet-panel"><AgentPanel :adjust-position="false"/></view></view></view>
</view></template>
<style scoped>
.status-safe-cover{position:fixed;top:0;left:0;right:0;background:var(--canvas);z-index:10;pointer-events:none}
.first-use-home{display:flex;flex-direction:column;align-items:center;margin-top:24px;padding:32px 16px;text-align:center}
.first-use-title{margin-top:16px;font-size:20px;font-weight:700;line-height:1.4}.first-use-title text{display:inline-block;white-space:nowrap}
.first-use-note{margin-top:12px;color:var(--ink-soft);font-size:15px;line-height:1.7}.first-use-start{width:100%;margin-top:24px}
.missing-note{position:relative;z-index:1;color:#e0c5b2;font-size: var(--font-aux);margin-bottom:22rpx}.shaki-shortcut{background:#fbefed;border:1px solid #eee1dc;border-radius:var(--radius-lg);padding:22rpx 24rpx;box-shadow:var(--shadow-card)}.shortcut-heading{display:flex;gap:14rpx;align-items:center}.shortcut-greeting{font-size: var(--font-card);font-weight:680;margin-top:4rpx}.shortcut-expand{margin-left:auto;flex-shrink:0;font-size:23rpx}.welcome-label{font-size:20rpx}.shortcut-input{display:flex;align-items:center;gap:12rpx;margin-top:18rpx;padding:12rpx 14rpx 12rpx 20rpx;background:white;border:1px solid #ede4df;border-radius:var(--radius-md);color:var(--ink-soft);font-size:24rpx}.shortcut-input>text{min-width:0;flex:1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.shortcut-send{width:55rpx;height:55rpx;line-height:55rpx;text-align:center;border-radius:50%;background:#526552;color:white;font-size: var(--font-card);flex-shrink:0}.shortcut-prompts{display:flex;flex-wrap:wrap;gap:16rpx;margin-top:16rpx;font-size: var(--font-aux);color:#735f51}.shortcut-prompts text{padding:6rpx 10rpx}.agent-overlay{position:fixed;top:0;right:0;bottom:0;left:0;z-index:100;background:rgba(28,30,27,.32)}.agent-sheet{position:absolute;left:0;right:0;width:min(100%,860px);margin:auto;background:var(--canvas);border-radius:var(--radius-lg) var(--radius-lg) 0 0;display:flex;flex-direction:column;padding-bottom:env(safe-area-inset-bottom);box-shadow:0 -12px 40px rgba(35,33,28,.12);overflow:hidden}.sheet-handle{width:70rpx;height:7rpx;background:#d6cdc6;border-radius:var(--radius-sm);align-self:center;margin:16rpx 0 6rpx;flex-shrink:0}.sheet-heading{display:flex;align-items:center;gap:14rpx;padding:12rpx 28rpx 18rpx;flex-shrink:0}.sheet-title{font-size: var(--font-card);font-weight:700;flex:1}.sheet-heading .link{font-size:23rpx}.sheet-close{font-size: var(--font-card);color:var(--ink-soft);padding:0 8rpx}.sheet-panel{flex:1;min-height:0}
</style>
