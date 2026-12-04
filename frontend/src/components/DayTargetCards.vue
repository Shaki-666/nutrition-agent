<script setup lang="ts">
import type {SummaryRead,TargetRead,UserRead} from '../../types/api'
import DailyTargetProgress from './DailyTargetProgress.vue'
defineProps<{targets:TargetRead|null;selectable?:boolean;selected?:'training'|'rest'|null;progress?:boolean;summary?:SummaryRead|null;goal?:UserRead['goal']|null}>()
const emit=defineEmits<{select:[day:'training'|'rest']}>()
const fmt=(value:number|null|undefined)=>value==null?'未知':String(value)
const kcal=(value:number|null|undefined)=>value==null?'未知':String(Math.round(value))
const days=[{key:'training_day',value:'training',title:'训练日'},{key:'rest_day',value:'rest',title:'休息日'}] as const
</script>
<template><view class="day-target-grid" :class="{selectable}">
  <template v-for="day in days" :key="day.key">
  <DailyTargetProgress v-if="progress&&targets" :targets="targets" :summary="summary??null" :day="day.value" :goal="goal" :selected="selected===day.value" @select="emit('select',day.value)"/>
  <view v-else class="card day-target" :class="[day.key,{selected:selected===day.value}]" :role="selectable?'button':undefined" :tabindex="selectable?0:undefined" :aria-pressed="selectable?selected===day.value:undefined" @click="selectable&&emit('select',day.value)" @keydown.enter="selectable&&emit('select',day.value)">
    <view class="target-top"><text class="target-name">{{day.title}}</text><text v-if="selectable" class="selection-dot">{{selected===day.value?'✓':''}}</text></view>
    <view class="target-energy metric-inline"><text class="target-number metric-number">{{kcal(day.key==='training_day'?targets?.training_day_target:targets?.rest_day_target)}}</text><text class="target-unit metric-unit">kcal</text></view>
    <view v-if="!selectable" class="target-macros"><view><text>蛋白质</text><text>{{fmt(targets?.protein_g)}} g</text></view><view><text>碳水</text><text>{{fmt(targets?.carbs_g[day.key])}} g</text></view><view><text>脂肪</text><text>{{fmt(targets?.fat_g)}} g</text></view></view>
    <text v-if="selectable" class="select-caption">{{selected===day.value?'当前选择':'点击选择'}}</text>
  </view>
  </template>
</view></template>
<style scoped>
.day-target-grid{display:flex;align-items:stretch}.day-target{flex:1;min-width:0;background:var(--sage-soft)}.day-target-grid>view+view{margin-left:12px}.day-target.rest_day{background:var(--coffee-soft)}.target-top{display:flex;align-items:center;justify-content:space-between}.target-name{font-size:var(--font-card);font-weight:700}.target-energy{margin:12px 0}.target-macros{border-top:1px solid rgba(90,85,75,.12);padding-top:12px;font-size:var(--font-body);line-height:1.8}.target-macros>view{display:flex;justify-content:space-between}.target-macros>view>text:first-child{color:var(--ink-soft)}.target-macros>view>text:last-child{white-space:nowrap;font-weight:600;margin-left:8px}.selection-dot{width:18px;height:18px;border:1px solid #b7aaa3;border-radius:50%;font-size:13px;line-height:16px;text-align:center;flex-shrink:0}.selectable .day-target{cursor:pointer;padding:16px;background:#fff;border-color:var(--line);box-shadow:none}.selectable .day-target.selected{background:var(--blush-soft);border-color:var(--blush-deep);box-shadow:0 3px 12px rgba(201,129,126,.12)}.selectable .day-target:focus{outline:none;box-shadow:0 0 0 2px var(--blush-deep)}.selected .selection-dot{background:var(--blush-deep);border-color:var(--blush-deep);color:white}.select-caption{font-size:var(--font-aux);color:var(--ink-soft)}.selected .select-caption{color:#946460}.selectable .target-number{letter-spacing:-1.2px}.selectable .target-unit{margin-left:6px}
@media(max-width:360px){.day-target-grid.selectable{margin-left:-8px;margin-right:-8px}.selectable .target-number{font-size:30px}}
@media(max-width:540px){.day-target-grid:not(.selectable){display:block}.day-target-grid:not(.selectable) .day-target+.day-target{margin-left:0}}
</style>
