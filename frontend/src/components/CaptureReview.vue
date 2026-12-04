<script setup lang="ts">
import { ref } from 'vue'
import { useAgentStore } from '../stores/agent'
const agent=useAgentStore()
const showRegions=ref(false)
const fmt=(v:unknown,u='')=>v==null?'未知':`${v}${u}`
</script>
<template><view v-if="agent.captureDraft" class="card capture-review">
  <view class="food-title">食品识别草稿 · 尚未保存</view><view class="muted">{{agent.captureDraft.provider==='openfoodfacts'?'外部社区商品资料，请核对。营养和配料需要继续补充。':agent.captureDraft.kind==='barcode'?'条码数字只用于查询，未命中时需要继续补充商品资料。':'本机OCR，请人工核对。照片未发给模型。'}}</view>
  <view v-if="agent.captureDraft.source_label" class="muted">商品身份来源：{{agent.captureDraft.source_label}}<view>{{agent.captureDraft.source_license}}</view></view>
  <template v-if="agent.captureDraft.kind==='nutrition'"><view>名称 {{agent.captureDraft.name||'待填写'}}</view><view>基准 {{agent.captureDraft.label_basis==='per_100ml'?'每100ml':agent.captureDraft.label_basis==='per_100g'?'每100g':agent.captureDraft.label_basis==='per_serving'?'每份':'未知，请选择'}}</view><view>能量 {{fmt(agent.captureDraft.nutrients?.energy_kcal,' kcal')}} · 蛋白质 {{fmt(agent.captureDraft.nutrients?.protein_g,'g')}}</view><view>净含量 {{fmt(agent.captureDraft.net_content,agent.captureDraft.net_content_unit||'')}}</view></template>
  <view v-else-if="agent.captureDraft.kind==='ingredients'">配料 {{agent.captureDraft.ingredients||'未完整识别，请手动核对或重拍'}}</view>
  <view v-else>条码 {{agent.captureDraft.barcode||'未取得唯一条码'}} · 商品资料尚待核对</view>
  <view v-if="agent.captureDraft.kind==='nutrition'&&agent.captureDraft.ingredients">配料 {{agent.captureDraft.ingredients}}</view>
  <view v-if="agent.captureDraft.quality==='partial'||agent.captureDraft.quality==='not_found'" class="muted">识别不完整，请手动核对。未知字段保持留空。</view>
  <template v-if="agent.captureDraft.regions?.length"><view class="link" @click="showRegions=!showRegions">{{showRegions?'收起':'查看分区原文'}}</view><view v-if="showRegions"><view v-for="(region,index) in agent.captureDraft.regions" :key="index" class="region-text"><view class="region-title">{{region.kind==='nutrition'?'营养表区域':region.kind==='ingredients'?'配料区域':'其他文字（不作配料）'}}</view>{{region.text}}</view></view></template>
  <view v-for="w in agent.captureDraft.warnings" :key="w" class="muted">{{w}}</view>
  <button class="button" @click="agent.openCaptureForm">编辑核对后确认保存</button><button class="button secondary" @click="agent.clearCapture">取消草稿</button>
</view></template>
<style scoped>.capture-review{font-size: var(--font-body);line-height:1.8;margin-top:20rpx}.food-title{font-size: var(--font-card);font-weight:700}.capture-review button{margin-top:18rpx}.muted{font-size:23rpx}.region-text{white-space:pre-wrap;word-break:break-word;background:var(--canvas);padding:12px;margin-top:8px;border-radius:12px;font-size:13px}.region-title{font-weight:700;margin-bottom:4px}</style>
