<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import type { MonthlySummaryRead, SummaryRead,PersonalTargetRead } from '../../../types/api'
import DayTargetCards from '../../components/DayTargetCards.vue'
import PersonalTargetNote from '../../components/PersonalTargetNote.vue'
import {useAgentStore} from '../../stores/agent'
import { api, localDate, localMonth } from '../../api/nutrition'
import { useSessionStore } from '../../stores/session'
import EmptyState from '../../components/EmptyState.vue'
import SectionHeader from '../../components/SectionHeader.vue'
import StatCard from '../../components/StatCard.vue'
import { friendlyError } from '../../utils/errors'

const session = useSessionStore()
const date = ref(localDate())
const month = ref(localMonth())
const daily = ref<SummaryRead | null>(null)
const monthly = ref<MonthlySummaryRead | null>(null)
const targets=ref<PersonalTargetRead|null>(null),agent=useAgentStore()
const error = ref('')
const loading = ref(false)
const format = (value: number | null | undefined, unit = '') => value === null || value === undefined ? '未知' : `${value}${unit}`
const activeDays = computed(() => monthly.value?.days.filter(day =>
  day.energy_kcal !== 0 || day.purchase_spend_cny !== 0 || day.incomplete_fields.length > 0) || [])
const maxEnergy = computed(() => Math.max(1, ...activeDays.value.map(day => day.energy_kcal || 0)))

async function loadDaily() {
  if (!session.userId) return
  loading.value = true
  try { daily.value = await api.daily(session.userId, date.value); error.value = '' }
  catch (e) { error.value = friendlyError(e, '每日统计加载失败') }
  finally { loading.value = false }
}
async function loadMonthly() {
  if (!session.userId) return
  try { monthly.value = await api.monthly(session.userId, month.value); error.value = '' }
  catch (e) { error.value = friendlyError(e, '月度统计加载失败') }
}
function changeDate(event: { detail: { value: string } }) { date.value = event.detail.value; loadDaily() }
function changeMonth(event: { detail: { value: string } }) { month.value = event.detail.value; loadMonthly() }
async function loadTargets(){if(!session.userId){targets.value=null;return}try{const profile=await api.getUser(session.userId);targets.value=await api.userTargets(session.userId,session.nTrain)}catch(e){error.value=friendlyError(e,'当前目标加载失败')}}
onShow(() => { session.restore(); loadDaily(); loadMonthly();loadTargets() })
watch(()=>session.targetRevision,loadTargets)
watch(()=>agent.changes,()=>{loadDaily();loadMonthly();loadTargets()})
</script>

<template>
  <view class="page">
    <view class="hero"><view class="eyebrow">Insights</view><view class="title">趋势来自真实记录</view><view class="subtitle">未知值保留为未知，真实零摄入显示为 0。</view></view>
    <view v-if="loading" class="card status-card loading"><view class="status-dot" />正在读取统计…</view>
    <view v-if="targets"><SectionHeader title="当前档案目标"/><DayTargetCards :targets="targets"/><PersonalTargetNote :targets="targets"/><view class="muted" style="margin:14rpx 0">当前目标不回改历史实际摄入。当天类型由你选择。</view></view>
    <SectionHeader title="每日统计" />
    <picker mode="date" :value="date" @change="changeDate"><view class="select">{{ date }}</view></picker>
    <view class="card" style="margin-top:18rpx">
      <view class="grid"><StatCard label="热量" :value="format(daily?.energy_kcal, ' kcal')" tone="sage" :unknown="daily?.energy_kcal==null"/><StatCard label="蛋白质" :value="format(daily?.protein_g, ' g')" :unknown="daily?.protein_g==null"/><StatCard label="分摊成本" :value="format(daily?.cost_cny, ' 元')" tone="coffee" :unknown="daily?.cost_cny==null"/><StatCard label="购买支出" :value="format(daily?.purchase_spend_cny, ' 元')" :unknown="daily?.purchase_spend_cny==null"/></view>
      <view v-if="daily?.incomplete_fields.length" class="muted" style="margin-top:18rpx">数据不完整：{{ daily.incomplete_fields.join('、') }}</view>
    </view>

    <SectionHeader title="月度统计" />
    <picker mode="date" fields="month" :value="month" @change="changeMonth"><view class="select">{{ month }}</view></picker>
    <view class="card" style="margin-top:18rpx">
      <view class="grid"><view class="metric"><view class="metric-label">月热量</view><view class="metric-value">{{ format(monthly?.energy_kcal, ' kcal') }}</view></view><view class="metric"><view class="metric-label">月饮食成本</view><view class="metric-value">{{ format(monthly?.cost_cny, ' 元') }}</view></view></view>
      <view class="divider" />
      <EmptyState v-if="!activeDays.length" title="本月暂无记录" note="添加饮食后，这里会显示每天的真实趋势。" />
      <view v-for="day in activeDays" :key="String(day.date)" class="row" style="margin-bottom:15rpx">
        <text class="muted" style="width:110rpx">{{ String(day.date).slice(5) }}</text>
        <view class="progress" style="flex:1"><view :style="{ width: `${Math.round(((day.energy_kcal || 0) / maxEnergy) * 100)}%` }" /></view>
        <text style="width:150rpx;text-align:right">{{ format(day.energy_kcal, ' kcal') }}</text>
      </view>
    </view>
    <view v-if="error" class="card status-card error"><view class="status-dot" />{{ error }}</view>
  </view>
</template>
