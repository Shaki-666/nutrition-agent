<script setup lang="ts">
import { reactive, watch } from 'vue'
import type { AgentItem, PriceInput } from '../../types/api'
import { useAgentStore } from '../stores/agent'
const props=defineProps<{item:AgentItem}>(),agent=useAgentStore()
const units=['g','ml','个','盒','袋','瓶','份']
const form=reactive({price:'',amount:'',unit:'g',content:'',contentUnit:'g',free:false,purchased:false})
watch(()=>props.item.price_draft,d=>{if(d){Object.assign(form,{price:d.price_cny==null?'':String(d.price_cny),amount:d.basis_amount==null?'':String(d.basis_amount),unit:d.basis_unit||props.item.unit||'g',content:d.unit_content==null?'':String(d.unit_content),contentUnit:d.content_unit||props.item.unit||'g',free:!!d.is_free,purchased:d.kind==='purchase'})}},{immediate:true})
function update(){if(!Number.isFinite(Number(form.price))||(!form.price&&!form.free)||!Number(form.amount)){agent.error='请填写金额和价格对应数量；未知可不填写。';return}const counted=!['g','ml'].includes(form.unit);if(counted&&!Number(form.content)){agent.error='请填写每个 / 每盒的实际净含量，不能猜测。';return}const price:PriceInput={price_cny:form.free?0:Number(form.price),basis_amount:Number(form.amount),basis_unit:form.unit,is_free:form.free,kind:form.purchased?'purchase':'reference',unit_content:counted?Number(form.content):null,content_unit:counted?form.contentUnit:null};agent.edit([{index:props.item.index,price}])}
function toggle(key:'free'|'purchased',event:Event){form[key]=Boolean((event as CustomEvent<{value:boolean}>).detail.value)}
</script>
<template><view class="price-editor">
  <view class="muted">默认是参考价，只计算食用成本。最终确认才保存。</view>
  <view class="price-row"><input v-model="form.price" type="digit" placeholder="金额" :disabled="agent.busy||form.free"/><text>元 /</text><input v-model="form.amount" type="digit" placeholder="数量" :disabled="agent.busy"/><picker :range="units" @change="form.unit=units[Number($event.detail.value)]"><view class="unit">{{form.unit}}⌄</view></picker></view>
  <view v-if="!['g','ml'].includes(form.unit)" class="price-row"><text>每{{form.unit}}</text><input v-model="form.content" type="digit" placeholder="真实净含量" :disabled="agent.busy"/><picker :range="['g','ml']" @change="form.contentUnit=['g','ml'][Number($event.detail.value)]"><view class="unit">{{form.contentUnit}}⌄</view></picker></view>
  <label class="price-check"><switch :checked="form.free" color="#8FA08C" @change="toggle('free',$event)"/>明确免费（0元）</label>
  <label class="price-check"><switch :checked="form.purchased" color="#8FA08C" @change="toggle('purchased',$event)"/>确实今天购买，计入购买支出</label>
  <view v-if="item.meal_id" class="muted">最终确认会修改卡片中这一条饮食的成本；其他历史记录不变。</view>
  <button class="mini-action" :disabled="agent.busy" @click="update">核对价格并更新预览</button>
</view></template>
<style scoped>.price-editor{background:var(--blush-soft);border-radius:var(--radius-sm);padding:20rpx;margin-top:16rpx;font-size:24rpx}.price-row{display:flex;align-items:center;gap:10rpx;margin:16rpx 0}.price-row input{flex:1;min-width:0;height:70rpx;background:white;border-radius:var(--radius-sm);padding:0 12rpx}.unit{padding:10rpx;background:white;border-radius:12rpx}.price-check{display:flex;align-items:center;gap:12rpx;font-size: var(--font-aux);margin:12rpx 0}.mini-action{font-size: var(--font-body);background:var(--sage-soft);margin-top:18rpx}</style>
