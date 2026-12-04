<script setup lang="ts">
import { computed } from 'vue'
import type { SummaryRead, TargetRead } from '../../types/api'
import { displayAmount, targetProgress } from '../utils/targetProgress'

const props = defineProps<{ summary: SummaryRead; targets: TargetRead; day: 'training' | 'rest' | null }>()
const energyTarget = computed(() => props.day === 'training' ? props.targets.training_day_target : props.day === 'rest' ? props.targets.rest_day_target : null)
const progress = computed(() => energyTarget.value == null ? null : targetProgress(props.summary.energy_kcal, energyTarget.value))
const nutrients = computed(() => [
  { name: '蛋白质', actual: props.summary.protein_g, target: props.targets.protein_g, unit: 'g' },
  { name: '碳水', actual: props.summary.carbohydrate_g, target: props.day ? props.targets.carbs_g[props.day === 'training' ? 'training_day' : 'rest_day'] : null, unit: 'g' },
  { name: '脂肪', actual: props.summary.fat_g, target: props.targets.fat_g, unit: 'g' },
  ...(props.summary.sodium_tracking_enabled ? [{ name: '钠', actual: props.summary.sodium_mg, target: props.summary.sodium_target_mg, unit: 'mg' }] : []),
])
</script>

<template>
  <view class="card daily-dashboard">
    <view class="dashboard-heading"><text class="dashboard-title">今日状态</text><text class="dashboard-day">{{ day === 'training' ? '训练日' : day === 'rest' ? '休息日' : '待选择类型' }}</text></view>
    <text class="dashboard-label">热量</text>
    <view class="dashboard-energy"><text class="dashboard-number" :class="{ unknown: summary.energy_kcal == null }">{{ displayAmount(summary.energy_kcal) }}</text><text class="dashboard-target">/ {{ energyTarget == null ? '待选择' : displayAmount(energyTarget) }}</text><text class="dashboard-unit">kcal</text></view>
    <view class="dashboard-track" :class="{ missing: progress?.width == null }"><view v-if="progress?.width != null" class="dashboard-fill" :class="{ exceeded: progress.exceeded }" :style="{ width: progress.width + '%' }" /></view>
    <view class="dashboard-caption" :class="{ exceeded: progress?.exceeded }">{{ !day ? '选择今天类型后查看热量进度' : progress?.percent == null ? '热量数据未知，无法计算进度' : `${progress.percent}%${progress.exceeded ? ' · 超过目标' : ' · 热量进度'}` }}</view>
    <view class="dashboard-nutrients"><view v-for="nutrient in nutrients" :key="nutrient.name" class="dashboard-row" :data-nutrient="nutrient.name"><text class="dashboard-name">{{ nutrient.name }}</text><view class="dashboard-values"><text class="dashboard-actual" :class="{ unknown: nutrient.actual == null }">{{ displayAmount(nutrient.actual) }}</text><text class="dashboard-goal">/ {{ nutrient.target == null ? '待选择' : displayAmount(nutrient.target) }}</text><text class="dashboard-unit">{{ nutrient.unit }}</text></view></view></view>
    <view class="dashboard-note">进度按已保存饮食展示；缺失营养保持未知。</view>
  </view>
</template>

<style scoped>
.daily-dashboard { margin-top: 16px; padding: 16px; border-radius: 20px; }
.dashboard-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.dashboard-title { font-size: 20px; font-weight: 700; }
.dashboard-day { margin-left: 12px; color: var(--ink-soft); font-size: 13px; }
.dashboard-label { font-size: 13px; color: var(--ink-soft); }
.dashboard-energy { display: flex; align-items: baseline; flex-wrap: nowrap; white-space: nowrap; margin: 6px 0 12px; }
.dashboard-number { font-size: 32px; font-weight: 700; line-height: 1.2; font-variant-numeric: tabular-nums; }
.dashboard-target, .dashboard-goal { margin-left: 8px; font-size: 16px; color: var(--ink-soft); }
.dashboard-unit { margin-left: 6px; font-size: 16px; color: var(--ink-soft); flex-shrink: 0; }
.dashboard-track { height: 8px; border-radius: 8px; background: var(--sage-soft); overflow: hidden; }
.dashboard-fill { height: 100%; background: var(--sage); border-radius: inherit; }
.dashboard-fill.exceeded { background: var(--warning); }
.dashboard-track.missing { background: repeating-linear-gradient(120deg, var(--line), var(--line) 6px, var(--canvas) 6px, var(--canvas) 12px); }
.dashboard-caption { margin-top: 6px; text-align: right; color: var(--ink-soft); font-size: 13px; }
.dashboard-caption.exceeded { color: var(--warning); }
.dashboard-nutrients { margin-top: 16px; border-top: 1px solid var(--line); padding-top: 6px; }
.dashboard-row { display: flex; align-items: baseline; justify-content: space-between; margin-top: 10px; }
.dashboard-name { font-size: 15px; flex-shrink: 0; }
.dashboard-values { display: flex; align-items: baseline; white-space: nowrap; flex-wrap: nowrap; margin-left: 12px; }
.dashboard-actual { font-size: 18px; font-weight: 650; }
.dashboard-note { margin-top: 12px; font-size: 13px; color: var(--ink-soft); }
</style>
