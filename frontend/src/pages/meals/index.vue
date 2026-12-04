<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import type { MealRead } from '../../../types/api'
import { api, localDate } from '../../api/nutrition'
import EmptyState from '../../components/EmptyState.vue'
import MealCard from '../../components/MealCard.vue'
import SectionHeader from '../../components/SectionHeader.vue'
import { useSessionStore } from '../../stores/session'
import { friendlyError } from '../../utils/errors'

const session=useSessionStore(), date=ref(localDate()), meals=ref<MealRead[]>([]), edits=reactive<Record<number,string>>({})
const message=ref(''), loading=ref(false), busyId=ref(0)
const prettyDate=computed(()=>{const chosen=new Date(`${date.value}T00:00:00`);return `${chosen.getMonth()+1}月${chosen.getDate()}日`})
async function load(){session.restore();message.value='';if(!session.userId)return;loading.value=true;try{meals.value=await api.meals(session.userId,date.value);meals.value.forEach(meal=>{edits[meal.id]=String(meal.amount)})}catch(e){message.value=friendlyError(e,'饮食记录加载失败')}finally{loading.value=false}}
async function save(meal:MealRead){const amount=Number(edits[meal.id]);if(!Number.isFinite(amount)||amount<=0){message.value='食用量必须大于 0';return}busyId.value=meal.id;try{await api.updateMeal(meal.id,meal.food_id?{user_id:session.userId,grams:amount}:{user_id:session.userId,amount,unit:meal.unit});await load();uni.showToast({title:'营养与成本已重算',icon:'success'})}catch(e){message.value=friendlyError(e,'修改失败')}finally{busyId.value=0}}
function remove(meal:MealRead){uni.showModal({title:'删除饮食记录',content:`确认删除 ${meal.food_name||'这条记录'}？`,success:async result=>{if(!result.confirm)return;busyId.value=meal.id;try{await api.deleteMeal(meal.id,session.userId);await load();uni.showToast({title:'已删除',icon:'success'})}catch(e){message.value=friendlyError(e,'删除失败')}finally{busyId.value=0}}})}
function changeDate(event:{detail:{value:string}}){date.value=event.detail.value;load()}
const goFood=(mealType?:string)=>{if(mealType)uni.setStorageSync('nutrition-pending-meal-type',mealType);uni.switchTab({url:'/pages/foods/search'})}
const goPantry=()=>uni.navigateTo({url:'/pages/pantry/index'})
onShow(load)
</script>
<template><view class="page">
  <view class="screen-head"><view><view class="kicker">MEAL JOURNAL</view><view class="screen-title">饮食记录</view></view><view class="tag outline">{{meals.length}} 条</view></view>
  <picker mode="date" :value="date" @change="changeDate"><view class="card date-card"><view><view class="date-main">{{prettyDate}}</view><view class="date-sub">{{date}} · 点击切换日期</view></view><view class="date-icon">⌄</view></view></picker>
  <SectionHeader title="按餐次快捷记录" action="搜索全部食品" @action="goFood()"/>
  <view class="meal-type-grid"><view v-for="item in [{k:'breakfast',m:'早',n:'早餐'},{k:'lunch',m:'午',n:'午餐'},{k:'dinner',m:'晚',n:'晚餐'},{k:'snack',m:'间',n:'加餐'}]" :key="item.k" class="meal-type" @click="goFood(item.k)"><view class="meal-type-mark">{{item.m}}</view><view class="meal-type-name">{{item.n}}</view></view></view>
  <view class="quick-card pantry-shortcut" @click="goPantry"><view class="quick-icon coffee">私</view><view><view class="quick-name">从个人食材库记录</view><view class="quick-help">包装食品与自己的价格</view></view><text>›</text></view>
  <SectionHeader title="当天记录"><template #aside><view class="tag outline">修改后自动重算</view></template></SectionHeader>
  <view v-if="loading" class="card status-card loading"><view class="status-dot"/>正在读取记录…</view>
  <view v-if="message" class="card status-card error"><view class="status-dot"/>{{message}}</view>
  <EmptyState v-if="!loading&&!meals.length" title="当天还没有记录" note="选择餐次后可以直接搜索并添加食物。" action="添加一餐" @action="goFood()"/>
  <MealCard v-for="meal in meals" :key="meal.id" :meal="meal" editable :amount="edits[meal.id]" :busy="busyId===meal.id" @update:amount="edits[meal.id]=$event" @save="save(meal)" @remove="remove(meal)"/>
</view></template>
<style scoped>.pantry-shortcut{margin-top:16rpx}.quick-icon.coffee{background:var(--coffee-soft);color:#7d6252}.pantry-shortcut>text{margin-left:auto;color:var(--ink-soft)}</style>
