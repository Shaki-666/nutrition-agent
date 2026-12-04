<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import {useAgentStore} from '../stores/agent'
import {useSessionStore} from '../stores/session'
import {messageId} from '../api/agent'
import {localDate} from '../api/nutrition'
import type {PlanningInput} from '../../types/api'
const agent=useAgentStore(),session=useSessionStore()
const calories=ref(''),budget=ref(''),name=ref(''),savingMeal=ref(''),details=ref(false),settings=ref(false)
const plan=computed(()=>agent.result?.planning)
const labels={breakfast:'早餐',lunch:'午餐',dinner:'晚餐',snack:'加餐'}
const strategies=[{key:'owned',label:'使用我的已有食材'},{key:'allow_new',label:'允许推荐新食品'},{key:'budget',label:'根据预算重新规划'}] as const
const strategyLabel=computed(()=>strategies.find(s=>s.key===(plan.value?.options.strategy||'owned'))?.label)
const statuses={ready:'待你核对',partial:'部分计划 · 待补充',needs_day:'先选择当天类型',needs_data:'需要补充食材信息',limits_exceeded:'超出已设约束 · 请调整'}
const fmt=(value:number|null|undefined,unit='')=>value==null?'未知':String(value)+unit
const projected=computed(()=>{const p=plan.value,c=p?.remaining.choices[0],a=p?.remaining.actual,t=p?.totals;if(!p?.remaining.day_type||!c||!a||!t||a.energy_kcal==null||a.protein_g==null||t.energy_kcal==null||t.protein_g==null)return '全天目标完成情况未知';return '吃完预计全天：'+fmt(Math.round((a.energy_kcal+t.energy_kcal)*100)/100,' kcal')+' · 蛋白质 '+fmt(Math.round((a.protein_g+t.protein_g)*100)/100,'g')})
watch(()=>plan.value?.options,o=>{calories.value=o?.calorie_cap==null?'':String(o.calorie_cap);budget.value=o?.budget_cny==null?'':String(o.budget_cny)},{immediate:true})
function regenerate(day?:'training'|'rest',strategy?:PlanningInput['strategy'],another=false){
  const p=plan.value;if(!p)return
  const cap=calories.value.trim()?Number(calories.value):null,price=budget.value.trim()?Number(budget.value):null
  if((cap!=null&&(!Number.isFinite(cap)||cap<=0||cap>20000))||(price!=null&&(!Number.isFinite(price)||price<0||price>100000))){agent.error='请填写有效的热量上限和食用预算，未知预算可留空。';return}
  if(day){uni.setStorageSync('nutrition-day-type-'+session.userId+'-'+localDate(),day);session.targetRevision++}
  void agent.regenerate({...p.options,calorie_cap:cap,budget_cny:price,strategy:strategy||p.options.strategy||'owned',day_type:day||p.options.day_type,day_date:day?localDate():p.options.day_date,variant:another?((p.options.variant||0)+1)%101:0})
}
function chooseStrategy(strategy:PlanningInput['strategy']){if(strategy==='budget')settings.value=true;regenerate(undefined,strategy)}
function chooseSodium(meal:'breakfast'|'lunch'|'dinner'|'snack',choice:'standard'|'lower_sodium'){const p=plan.value;if(p)void agent.regenerate({...p.options,sodium_choices:{...p.options.sodium_choices,[meal]:choice}})}
function save(){const action=agent.result;if(!action?.action_id||!action.revision||!savingMeal.value||!name.value.trim())return;void agent.previewCombination({user_id:session.userId,message_id:messageId(),name:name.value.trim(),meal_type:savingMeal.value as 'breakfast'|'lunch'|'dinner'|'snack',source_action_id:action.action_id,source_revision:action.revision})}
const allPersonal=(indices:number[])=>indices.every(i=>agent.result?.items?.[i]?.selected?.kind==='personal')
</script>
<template>
  <view v-if="plan" :id="'planning-result-'+agent.result?.revision" class="card planning-card">
    <view class="row plan-heading"><text class="plan-title">Shaki {{plan.options.scope==='day'?'一日计划':'推荐'+labels[plan.options.meal_type||'dinner']}}</text><text class="tag outline">可编辑估算</text></view>
    <view class="plan-status">{{agent.result?.state==='COMPLETED'?'已记录':agent.result?.state==='CANCELLED'?'已取消':statuses[plan.status]}} · {{strategyLabel}}</view>
    <view v-if="plan.status==='needs_day'" class="actions"><button class="button secondary" :disabled="agent.busy" @click="regenerate('training')">今天训练</button><button class="button secondary" :disabled="agent.busy" @click="regenerate('rest')">今天休息</button></view>
    <view v-for="meal in plan.meals" :key="meal.meal_type" class="plan-meal">
      <view v-if="plan.options.scope==='day'" class="meal-title">{{labels[meal.meal_type]}}</view>
      <view class="plan-dish">{{meal.item_indices.map(i=>agent.result?.items?.[i]?.food_name).join(' + ')||'暂无可用搭配'}}</view>
      <view v-if="meal.item_indices.length" class="plan-overview">
        <view class="metric-inline"><text class="metric-number">{{meal.totals.energy_kcal==null?'未知':Math.round(meal.totals.energy_kcal)}}</text><text v-if="meal.totals.energy_kcal!=null" class="metric-unit">kcal</text></view>
        <view class="plan-cost"><text class="muted">食用成本</text><view :class="{unknown:meal.totals.cost_cny==null}">{{meal.totals.cost_cny==null?'未知':'¥'+meal.totals.cost_cny.toFixed(2)}}</view></view>
      </view>
      <view v-if="meal.item_indices.length" class="plan-macros"><view><text>蛋白质</text><view>{{fmt(meal.totals.protein_g,'g')}}</view></view><view><text>碳水</text><view>{{fmt(meal.totals.carbohydrate_g,'g')}}</view></view><view><text>脂肪</text><view>{{fmt(meal.totals.fat_g,'g')}}</view></view></view>
      <view v-if="plan.remaining.actual.sodium_tracking_enabled&&meal.item_indices.length" class="sodium-plan">钠 {{fmt(meal.totals.sodium_mg,' mg')}} · {{plan.options.sodium_choices?.[meal.meal_type]==='lower_sodium'?'已选择低钠方案':'原推荐方案'}}</view>
      <view v-for="alternative in plan.sodium_alternatives?.filter(a=>a.meal_type===meal.meal_type)" :key="alternative.meal_type" class="sodium-alternative">
        <view class="plan-dish">{{alternative.choice==='lower_sodium'?'可选 · 钠更少的方案':'可选 · 原推荐方案'}}</view>
        <view class="food-line" v-for="food in alternative.foods" :key="food.kind+'-'+food.food_id"><text class="food-name">{{food.name}}</text><text>{{food.amount}}{{food.unit}}</text></view>
        <view class="sodium-plan">{{fmt(alternative.totals.energy_kcal,' kcal')}} · 蛋白质 {{fmt(alternative.totals.protein_g,'g')}}<view>钠 {{fmt(alternative.totals.sodium_mg,' mg')}} · 食用成本 {{fmt(alternative.totals.cost_cny,' 元')}}</view></view>
        <view class="source-note">{{alternative.notice}}</view><button v-if="agent.pending" class="button secondary" :disabled="agent.busy" @click="chooseSodium(meal.meal_type,alternative.choice)">选择此方案 · 重新核对</button>
      </view>
      <view v-if="meal.item_indices.length" class="food-list-label">{{allPersonal(meal.item_indices)?'使用我的食品':'食品清单 · 新食材需自行备齐'}}</view>
      <view v-else class="muted">未找到满足约束的已核验食材。请补充个人食品、营养或价格，也可以明确允许推荐新食品。</view>
      <view v-for="i in meal.item_indices" :key="i" class="food-line"><text class="food-check">{{agent.result?.items?.[i]?.selected?.kind==='personal'?'✓':'+'}}</text><text class="food-name">{{agent.result?.items?.[i]?.food_name}}</text><text class="food-amount">{{agent.result?.items?.[i]?.amount}}{{agent.result?.items?.[i]?.unit}}</text></view>
      <view v-if="meal.item_indices.length" class="meal-limit">{{meal.calorie_limit==null&&meal.budget_limit==null?'单餐份量可调整':meal.within_limits?'在已设上限内':'需要调整或补价'}}<text v-if="meal.budget_limit!=null"> · 预算 ¥{{meal.budget_limit}}</text><view>单餐参考 {{fmt(meal.reference.energy_kcal,' kcal')}}，全天才评判是否达标。</view></view>
      <text v-if="meal.item_indices.length&&agent.result?.state!=='CANCELLED'&&allPersonal(meal.item_indices)" class="link save-combination" @click="savingMeal=meal.meal_type;name='常用'+labels[meal.meal_type]">保存为常用搭配 →</text>
      <view v-else-if="meal.item_indices.length&&!allPersonal(meal.item_indices)" class="muted">保存搭配前，请先将新食品导入个人食材库。</view>
    </view>
    <view v-if="(plan.meals||[]).some(m=>m.item_indices.length)" class="day-outcome"><template v-if="agent.result?.state==='COMPLETED'">已保存至饮食记录 · 首页已刷新<view>实际摄入与全天状态请查看今日营养。</view></template><template v-else>{{projected}}<view>{{plan.projected_daily_status==='compliant'?'预计全天达标':plan.projected_daily_status==='unknown'?'数据不全，达标未知':'预计全天尚未达标'}}</view><view>建议未计入摄入 · 目标和份量均为估算</view></template></view>
    <view v-if="agent.pending" class="plan-controls">
      <view class="plan-buttons"><button class="button secondary" :disabled="agent.busy||!(plan.meals||[]).some(m=>m.item_indices.length)" @click="agent.planningEditOpen=!agent.planningEditOpen">{{agent.planningEditOpen?'收起调整':'调整份量'}}</button><button class="button secondary" :disabled="agent.busy" @click="regenerate(undefined,undefined,true)">换一种</button></view>
      <view v-if="agent.hasEstimate&&agent.canConfirm" class="estimate-check" @click="!agent.busy&&(agent.acceptEstimated=!agent.acceptEstimated)"><text class="check-box" :class="{checked:agent.acceptEstimated}">{{agent.acceptEstimated?'✓':''}}</text><text>已核对食材余量，并接受建议份量</text></view>
      <button class="button plan-record" :disabled="agent.busy||!agent.canConfirm" @click="agent.confirm">{{plan.options.scope==='day'?'确认记录计划中的餐次':'记录这顿'}}</button>
      <view class="plan-footer"><text class="link" @click="!agent.busy&&(settings=!settings)">{{settings?'收起策略':'策略与预算'}}</text><text class="link" @click="!agent.busy&&agent.cancel()">取消配餐</text></view>
    </view>
    <view v-if="settings&&agent.pending" class="plan-settings">
      <button v-for="s in strategies" :key="s.key" class="strategy-button" :class="{chosen:(plan.options.strategy||'owned')===s.key}" :disabled="agent.busy" @click="chooseStrategy(s.key)">{{s.label}}</button>
      <view v-if="plan.options.scope==='meal'" class="field"><text class="label">本餐热量上限 kcal · 可留空</text><input v-model="calories" class="input plan-calories" type="digit"/></view>
      <view class="field"><text class="label">食用预算 元 · 可留空</text><input v-model="budget" class="input plan-budget" type="digit"/></view><button class="button secondary" :disabled="agent.busy" @click="regenerate()">按当前设置重新搭配</button>
    </view>
    <view v-if="savingMeal" class="save-form"><input v-model="name" class="input" maxlength="80" placeholder="搭配名称"/><button class="button secondary" :disabled="agent.busy||!name.trim()" @click="save">核对并保存模板</button></view>
    <view class="plan-details"><text class="link" @click="details=!details">{{details?'收起':'查看'}}数据依据与限制</text><view v-if="details" class="note"><view v-for="(notice,i) in plan.notices" :key="i">{{notice}}</view><view v-for="(reason,i) in plan.excluded" :key="i">未使用：{{reason}}</view></view></view>
  </view>
</template>
<style scoped>
.sodium-plan{font-size:15px;line-height:1.7;margin:8px 0;color:var(--ink-soft)}.sodium-alternative{padding:12px;background:var(--sage-soft);border-radius:var(--radius-sm);margin:12px 0}.sodium-alternative .button{margin-top:12px}.sodium-alternative .source-note{font-size:13px;line-height:1.6;margin-top:8px}
.planning-card{border-color:#d8e2d5}.plan-heading{align-items:flex-start;flex-wrap:wrap;gap:8px}.plan-title{font-size:var(--font-card);font-weight:700}.plan-status,.food-list-label,.meal-limit,.day-outcome,.plan-details{font-size:var(--font-aux);line-height:var(--line-body);color:var(--ink-soft)}.plan-status{margin-top:8px}.plan-meal{padding:16px 0;border-bottom:1px solid var(--line)}.plan-dish{font-size:var(--font-body);font-weight:600;color:var(--ink-soft);margin-bottom:12px}.plan-overview{display:flex;align-items:center;justify-content:space-between;gap:12px}.plan-cost{text-align:right;font-size:var(--font-body);font-weight:700}.plan-cost .muted{font-size:var(--font-aux);font-weight:400}.plan-macros{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;padding:12px 0}.plan-macros text{font-size:var(--font-aux);color:var(--ink-soft)}.plan-macros view>view{font-size:var(--font-body);font-weight:600;margin-top:4px;white-space:nowrap}.food-list-label{margin:4px 0 8px}.food-line{display:flex;align-items:baseline;gap:8px;padding:6px 0;font-size:var(--font-body)}.food-check{color:#648166}.food-name{flex:1;min-width:0}.food-amount{font-size:var(--font-amount);font-weight:600;white-space:nowrap}.meal-limit{margin-top:12px}.save-combination{display:block;margin-top:12px;font-size:var(--font-aux)}.day-outcome{margin:12px 0}.plan-buttons{display:flex;gap:8px;margin:12px 0}.plan-buttons .button{flex:1;min-width:0;margin:0}.plan-buttons .button+.button{margin-left:8px}.plan-footer{display:flex;justify-content:space-between;margin:12px 0;font-size:var(--font-aux)}.plan-settings{border-top:1px solid var(--line);padding-top:12px}.strategy-button{font-size:var(--font-body);height:var(--button-height);line-height:var(--button-height);border-radius:var(--radius-md);background:var(--canvas);margin-bottom:8px}.strategy-button.chosen{background:var(--sage-soft);color:#526b55}.save-form .button{margin-top:12px}.plan-details{padding-top:12px}.note>view{margin-top:8px}.estimate-check{display:flex;align-items:center;gap:8px;font-size:var(--font-aux);margin:12px 0;line-height:1.5}.check-box{width:20px;height:20px;border:1px solid #8c9d88;border-radius:4px;text-align:center;flex-shrink:0}.checked{color:white;background:#6f826c}.actions{margin-top:12px}@media(max-width:350px){.plan-overview{align-items:flex-start;flex-direction:column}.plan-cost{text-align:left;display:flex;gap:8px;align-items:baseline}}
</style>
