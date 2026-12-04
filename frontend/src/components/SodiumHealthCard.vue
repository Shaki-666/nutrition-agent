<script setup lang="ts">
import {computed, ref} from 'vue'
import type {SummaryRead} from '../../types/api'
import {sodiumProgress} from '../utils/sodium'
const props=defineProps<{summary:SummaryRead; expanded?:boolean}>()
const open=ref(Boolean(props.expanded))
const progress=computed(()=>sodiumProgress(props.summary.sodium_mg,props.summary.sodium_target_mg))
</script>
<template>
  <view v-if="summary.sodium_tracking_enabled" class="card sodium-health">
    <view class="health-heading" @click="open=!open"><text class="health-title">健康指标 · 钠</text><text class="health-toggle">{{open?'收起':'展开'}}</text></view>
    <view v-if="open" class="sodium-content">
      <view class="sodium-value"><text class="sodium-number">{{summary.sodium_mg==null?'未知':summary.sodium_mg}}</text><text class="sodium-unit">/ {{summary.sodium_target_mg}} mg</text></view>
      <view class="sodium-track" :class="{unknown:!progress}"><view v-if="progress" class="sodium-fill" :style="{width:progress.width+'%'}"/></view>
      <view class="sodium-note">{{progress?progress.percent+'% · 每日参考目标':'含缺失钠数据，无法计算完整摄入量'}}{{progress&&progress.percent>100?' · 超过参考目标':''}}</view>
      <view class="sodium-note">钠指标仅作为饮食参考，不作为医疗判断。</view>
    </view>
  </view>
</template>
<style scoped>
.sodium-health{margin-top:16px;min-width:0}.health-heading{display:flex;align-items:center;justify-content:space-between;min-height:28px}.health-title{font-size:16px;font-weight:650}.health-toggle{font-size:13px;color:var(--ink-soft);margin-left:12px}.sodium-content{margin-top:12px}.sodium-value{display:flex;align-items:baseline;white-space:nowrap}.sodium-number{font-size:18px;font-weight:700}.sodium-unit{font-size:16px;margin-left:8px;color:var(--ink-soft)}.sodium-track{height:8px;border-radius:8px;background:var(--sage-soft);overflow:hidden;margin-top:12px}.sodium-fill{height:100%;background:var(--sage);border-radius:8px}.sodium-track.unknown{background:repeating-linear-gradient(135deg,var(--line),var(--line) 5px,var(--canvas) 5px,var(--canvas) 10px)}.sodium-note{font-size:13px;color:var(--ink-soft);line-height:1.6;margin-top:8px}
</style>
