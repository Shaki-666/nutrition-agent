<script setup lang="ts">
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import type { FoodRead, ResolveRead, UserFoodRead } from '../../../types/api'
import FoodCard from '../../components/FoodCard.vue'
import { api, localDate } from '../../api/nutrition'
import { useSessionStore } from '../../stores/session'
import EmptyState from '../../components/EmptyState.vue'
import SectionHeader from '../../components/SectionHeader.vue'
import { friendlyError } from '../../utils/errors'
import { useAgentStore } from '../../stores/agent'

const session = useSessionStore()
const keyword = ref('米饭')
const resolverText = ref('200g米饭')
const resolved = ref<ResolveRead | null>(null)
const foods = ref<FoodRead[]>([])
const personalFoods=ref<UserFoodRead[]>([])
const selected = ref<FoodRead | null>(null)
const grams = ref('100')
const price = ref('')
const packageWeight = ref('500')
const isFree = ref(false)
const message = ref('')
const mealType = ref<'breakfast' | 'lunch' | 'dinner' | 'snack'>('snack')
const mealTypeLabels = { breakfast: '早餐', lunch: '午餐', dinner: '晚餐', snack: '加餐' }
const loading = ref(false)
const resolving = ref(false)
const saving = ref(false)

function ready() {
  session.restore()
  if (!session.userId) {
    uni.showToast({ title: '请先设置身体资料', icon: 'none' })
    uni.switchTab({ url: '/pages/profile/index' })
    return false
  }
  return true
}
async function search() {
  if (!keyword.value.trim() || loading.value) return
  loading.value = true
  try { const [publicResults,personalResults]=await Promise.all([api.searchFoods(keyword.value.trim()),session.userId?api.userFoods(session.userId,keyword.value.trim()):Promise.resolve([])]);foods.value=publicResults;personalFoods.value=personalResults;message.value = '' }
  catch (e) { message.value = friendlyError(e, '搜索失败') }
  finally { loading.value = false }
}
async function resolve() {
  if (!resolverText.value.trim() || resolving.value) return
  resolving.value = true
  try { resolved.value = await api.resolveFood(resolverText.value); if (resolved.value.grams) grams.value = String(resolved.value.grams); message.value = '' }
  catch (e) { message.value = friendlyError(e, '解析失败') }
  finally { resolving.value = false }
}
async function savePrice() {
  if (!selected.value || !ready() || saving.value) return
  if (!isFree.value && !price.value) { message.value = '未知价格请留空；保存价格时必须输入正数或明确选择免费'; return }
  saving.value = true
  try {
    await api.addPrice(selected.value.id, { user_id: session.userId, price_cny: isFree.value ? 0 : Number(price.value),
      package_weight: Number(packageWeight.value), unit: 'g', purchase_date: localDate(), is_free: isFree.value })
    message.value = isFree.value ? '已记录明确免费价格' : '已记录购买价格'
  } catch (e) { message.value = friendlyError(e, '价格保存失败') }
  finally { saving.value = false }
}
async function logMeal() {
  if (!selected.value || !ready() || saving.value) return
  const weight = Number(grams.value)
  if (!Number.isFinite(weight) || weight <= 0) { message.value = '食用重量必须大于 0'; return }
  saving.value = true
  try {
    await api.addMeal({ user_id: session.userId, food_id: selected.value.id, grams: Number(grams.value), meal_type: mealType.value })
    uni.showToast({ title: '已记录饮食', icon: 'success' })
  } catch (e) { message.value = friendlyError(e, '记录失败') }
  finally { saving.value = false }
}
function changeFree(event: Event) { isFree.value = Boolean((event as CustomEvent<{ value: boolean }>).detail.value) }
function openPantry(){uni.navigateTo({url:'/pages/pantry/index'})}
onShow(async () => {
  const pending = String(uni.getStorageSync('nutrition-pending-meal-type') || '')
  if (['breakfast', 'lunch', 'dinner', 'snack'].includes(pending)) {
    mealType.value = pending as typeof mealType.value
    uni.removeStorageSync('nutrition-pending-meal-type')
  }
  if(ready()){
    try{const context=await useAgentStore().navigationContext();if(context?.card.target==='food_search'&&context.card.food_name){keyword.value=context.card.food_name;await search();return}}
    catch(cause){message.value=friendlyError(cause,'搜索上下文恢复失败')}
    await search()
  }
})
</script>

<template>
  <view class="page">
    <view class="hero"><view class="eyebrow">Food discovery</view><view class="title">找到，再准确记录</view><view class="subtitle">支持中文名称、别名、条形码数据与常见份量解析。</view></view>
    <SectionHeader title="自然输入解析" />
    <view class="card">
      <view class="field"><text class="label">例如：两个鸡蛋、200g米饭</text><input v-model="resolverText" class="input" /></view>
      <button class="button secondary" :disabled="resolving" @click="resolve">{{ resolving ? '解析中…' : '解析份量' }}</button>
      <view v-if="resolved" style="margin-top:20rpx">
        <view class="row"><text>{{ resolved.food_name || '未匹配食品' }}</text><text class="tag" :class="{ warn: resolved.confirmation_required }">{{ resolved.grams === null ? '待确认重量' : `${resolved.grams} g` }}</text></view>
        <view class="muted" style="margin-top:10rpx">{{ resolved.message }}</view>
        <view v-if="resolved.confirmation_required" class="confirm-note">这是估算份量，请确认实际重量后再记录。</view>
      </view>
    </view>

    <SectionHeader title="食品搜索" />
    <view class="tag outline" style="margin:0 4rpx 18rpx">将记录到：{{ mealTypeLabels[mealType] }}</view>
    <view class="card row"><input v-model="keyword" class="input" placeholder="米饭 / 鸡蛋 / 条形码" @confirm="search" /><button class="button small" :disabled="loading" @click="search">{{loading?'搜索中…':'搜索'}}</button></view>
    <SectionHeader v-if="personalFoods.length" title="你的个人食品"/>
    <FoodCard v-for="food in personalFoods" :key="food.id" :food="food" @record="search" @edit="openPantry" @remove="openPantry"/>
    <EmptyState v-if="!loading && !foods.length&&!personalFoods.length" title="没有找到食品" note="换一个中文名称、别名或条形码试试。" />
    <view v-for="food in foods" :key="food.id" class="card" @click="selected = food">
      <view class="row"><view><view style="font-weight:720">{{ food.name }}</view><view class="muted">{{ food.source }} · {{ food.source_license || '许可未标注' }}</view></view><text class="tag">{{ food.data_confidence === 'verified' ? '已核验' : '估算' }}</text></view>
      <view class="grid" style="margin-top:18rpx"><text class="muted">{{ food.nutrients_per_100g.energy_kcal ?? '未知' }} kcal</text><text class="muted">蛋白质 {{ food.nutrients_per_100g.protein_g ?? '未知' }} g</text></view>
    </view>

    <view v-if="selected" class="card">
      <view class="section-title" style="margin-top:0">记录 {{ selected.name }}</view>
      <view class="field"><text class="label">食用重量（g）</text><input v-model="grams" class="input" type="digit" /></view>
      <view class="actions"><button class="button" :disabled="saving" @click="logMeal">{{saving?'提交中…':'记录饮食'}}</button><button class="button secondary" :disabled="saving" @click="selected = null">取消</button></view>
      <view class="divider" />
      <view class="muted" style="margin-bottom:16rpx">包装价格可选。不填写表示未知，不会当作免费。</view>
      <view class="grid"><view class="field"><text class="label">价格（元）</text><input v-model="price" class="input" type="digit" :disabled="isFree" /></view><view class="field"><text class="label">包装重量（g）</text><input v-model="packageWeight" class="input" type="digit" /></view></view>
      <label class="row" style="justify-content:flex-start;margin-bottom:18rpx"><switch :checked="isFree" color="#196b4c" @change="changeFree" /><text>明确免费（价格为 0）</text></label>
      <button class="button secondary" :disabled="saving" @click="savePrice">{{saving?'保存中…':'保存购买价格'}}</button>
    </view>
    <view v-if="message" class="card" :class="{ unknown: message.includes('失败') }">{{ message }}</view>
  </view>
</template>

<style scoped>.confirm-note{margin-top:14rpx;padding:14rpx 16rpx;border-radius:var(--radius-sm);background:#f6eadf;color:var(--warning);font-size: var(--font-aux);line-height:1.5}</style>
