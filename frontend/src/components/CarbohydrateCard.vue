<script setup lang="ts">
import { computed } from 'vue'
import { useAgentStore } from '../stores/agent'
import { displayAmount } from '../utils/targetProgress'
const agent=useAgentStore(),card=computed(()=>agent.result?.carbohydrate)
const meals=[{key:'breakfast',label:'早餐'},{key:'lunch',label:'午餐'},{key:'dinner',label:'晚餐'},{key:'snack',label:'加餐'}] as const
</script>
<template><view v-if="card" class="card carbohydrate-card">
  <view class="carb-title">调整碳水</view>
  <view class="carb-note">先选择每日目标或这顿配餐，再由你确认数量。不会自动改变历史饮食。</view>
  <template v-if="agent.pending">
    <view class="carb-scopes"><button class="button secondary" :class="{chosen:card.scope==='daily'}" :disabled="agent.busy" @click="agent.configureCarbohydrate('daily',true)">每日目标</button><button class="button secondary" :class="{chosen:card.scope==='meal'}" :disabled="agent.busy" @click="agent.configureCarbohydrate('meal',true)">这顿配餐</button></view>
    <template v-if="card.scope!=='choose'">
      <view class="field"><text class="label">{{card.scope==='daily'?'在v1基础上的每日额外碳水（g）':'这顿配餐的碳水下限（g）'}}</text><input v-model="agent.carbQuantity" class="input carb-quantity" type="digit" :disabled="agent.busy" placeholder="由你填写克数，不默认增加"/></view>
      <template v-if="card.scope==='daily'"><view class="carb-note">目前额外量 {{card.current_extra_g}}g。0g 表示恢复v1目标；蛋白质和脂肪保持不变。</view><view class="carb-consent" @click="!agent.busy&&(agent.carbAccept=!agent.carbAccept)"><text class="carb-check" :class="{checked:agent.carbAccept}">{{agent.carbAccept?'✓':'○'}}</text><text>接受对应热量变化，不自动降低脂肪</text></view></template>
      <template v-else><view class="carb-meals"><button v-for="meal in meals" :key="meal.key" class="mini-meal" :class="{chosen:agent.carbMeal===meal.key}" :disabled="agent.busy" @click="agent.carbMeal=meal.key">{{meal.label}}</button></view><view class="carb-note">每日目标不变。继续遵守你给出的热量、蛋白质和预算限制；食材不足时会说明。</view></template>
      <button class="button secondary carb-preview" :disabled="agent.busy" @click="agent.configureCarbohydrate(card.scope==='meal'?'meal':'daily')">{{card.scope==='daily'?'更新目标预览':'生成配餐预览'}}</button>
    </template>
  </template>
  <view v-if="card.after&&card.before" class="carb-comparison"><view class="carb-compare-heading">{{agent.result?.state==='COMPLETED'?'已确认的目标变化':'目标变化 · 尚未保存'}}</view><view v-for="day in (['training','rest'] as const)" :key="day" class="carb-compare-row"><text>{{day==='training'?'训练日':'休息日'}}</text><view>{{displayAmount(day==='training'?card.before.training_day_target:card.before.rest_day_target)}} → {{displayAmount(day==='training'?card.after.training_day_target:card.after.rest_day_target)}} kcal<view class="carb-note">碳水 {{displayAmount(card.before.carbs_g[day==='training'?'training_day':'rest_day'])}} → {{displayAmount(card.after.carbs_g[day==='training'?'training_day':'rest_day'])}} g</view></view></view><view class="carb-note">基于v1的个人设置：每天额外 {{card.after.extra_carbohydrate_g}}g 碳水 / {{card.after.extra_energy_kcal}}kcal。</view></view>
  <template v-if="agent.pending"><button v-if="card.scope==='daily'" class="button carb-confirm" :disabled="agent.busy||!agent.canConfirm" @click="agent.confirm">确认调整每日目标</button><button class="button secondary carb-cancel" :disabled="agent.busy" @click="agent.cancel">取消这次调整</button><view class="carb-note">预览30分钟有效；修改克数或身体档案后需重新核对。</view></template>
</view></template>
<style scoped>
.carbohydrate-card{padding:16px;border-radius:20px}.carb-title{font-size:20px;font-weight:700}.carb-note{font-size:13px;color:var(--ink-soft);line-height:1.6;margin-top:8px}.carb-scopes{display:flex;margin:16px 0}.carb-scopes>.button{flex:1;margin:0;min-width:0;padding:0 8px;font-size:15px}.carb-scopes>.button+.button{margin-left:12px}.chosen{background:var(--blush-soft)!important;border:1px solid #d9a9a0!important}.carb-consent{display:flex;align-items:center;font-size:15px;margin:16px 0;line-height:1.6}.carb-check{margin-right:8px;color:#976c65;font-size:20px;flex-shrink:0}.carb-meals{display:flex;margin-top:16px}.mini-meal{flex:1;min-width:0;margin:0;font-size:13px;line-height:40px;padding:0;background:var(--canvas);border:1px solid var(--line);border-radius:12px}.mini-meal+.mini-meal{margin-left:6px}.carb-preview,.carb-confirm,.carb-cancel{margin-top:12px}.carb-comparison{margin-top:16px;border-top:1px solid var(--line);padding-top:12px}.carb-compare-heading{font-size:16px;font-weight:650}.carb-compare-row{display:flex;justify-content:space-between;margin-top:12px;font-size:15px}.carb-compare-row>text{flex-shrink:0;margin-right:12px}.carb-compare-row>view{min-width:0;text-align:right;line-height:1.6}
</style>
