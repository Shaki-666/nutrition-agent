<script setup lang="ts">
import type {RemainingRead} from '../../types/api'
import {ref} from 'vue'
defineProps<{data:RemainingRead;compact?:boolean}>()
const expanded=ref(false)
const fmt=(v:number|null|undefined,u='')=>v==null?'未知':`${v}${u}`
const fields=[{key:'energy_kcal',label:'热量',unit:'kcal'},{key:'protein_g',label:'蛋白质',unit:'g'},{key:'carbohydrate_g',label:'碳水',unit:'g'},{key:'fat_g',label:'脂肪',unit:'g'}] as const
const statuses:Record<string,string>={compliant:'全天目前已达标',failed:'全天目前尚未达标',normal:'今天尚无热量记录',unknown:'数据不完整，达标未知'}
</script>
<template><view class="card remaining-card"><view class="title">今天的剩余额度</view><view class="muted">{{data.day_type?'已明确当天类型':'未选择当天类型，展示两套结果'}} · 估算值</view><text v-if="compact" class="link detail" @click="expanded=!expanded">{{expanded?'收起':'查看全天目标、实际摄入与剩余'}}</text><template v-if="!compact||expanded"><view v-for="goal in data.choices" :key="goal.day_type" class="goal"><view class="row"><text>{{goal.day_type==='training'?'训练日':'休息日'}}</text><text class="status">{{statuses[goal.daily_status]}}</text></view><view class="header"><text>营养</text><text>目标</text><text>已摄入</text><text>剩余</text></view><view v-for="field in fields" :key="field.key" class="values"><text>{{field.label}}</text><text>{{fmt(goal.target[field.key])}}</text><text>{{fmt(data.actual[field.key])}}</text><text>{{fmt(goal.remaining[field.key],field.unit)}}</text></view></view><view class="note">{{data.notice}}</view></template></view></template>
<style scoped>.remaining-card{margin:20rpx 0}.title{font-size: var(--font-card);font-weight:700;margin-bottom:12rpx}.goal{padding-top:24rpx}.goal>.row{font-size: var(--font-body);font-weight:650;margin-bottom:12rpx}.status{font-size: var(--font-aux);color:var(--ink-soft);font-weight:400}.header,.values{display:grid;grid-template-columns:.8fr 1fr 1fr 1.2fr;gap:8rpx;font-size: var(--font-aux);text-align:right;padding:10rpx 0}.header{color:var(--ink-soft)}.header text:first-child,.values text:first-child{text-align:left}.values{border-top:1px solid var(--line);font-size: var(--font-aux);overflow-wrap:anywhere}.note{font-size: var(--font-aux);color:var(--ink-soft);line-height:1.65;margin-top:18rpx}</style>
