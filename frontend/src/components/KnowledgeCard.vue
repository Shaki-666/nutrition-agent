<script setup lang="ts">
import { ref, watch } from 'vue'
import type { KnowledgeAnswer } from '../../types/api'
const props=defineProps<{answer:KnowledgeAnswer;requestId:string}>()
const expanded=ref(false)
watch(()=>props.requestId,()=>expanded.value=false)
function openSource(url:string){
  // Links come from reviewed backend metadata, never a model-generated URL.
  if(!/^https:\/\//.test(url))return
  // #ifdef H5
  window.open(url,'_blank','noopener,noreferrer')
  // #endif
  // #ifdef APP-PLUS
  plus.runtime.openURL(url,()=>uni.showToast({title:'链接打开失败，请复制来源地址',icon:'none'}))
  // #endif
}
function copySource(url:string){uni.setClipboardData({data:url})}
</script>
<template>
  <view class="card knowledge-card">
    <view class="knowledge-heading"><text>营养知识</text><text class="evidence-tag">{{answer.status==='found'?'已核验依据':'资料边界'}}</text></view>
    <view class="knowledge-conclusion">{{answer.conclusion}}</view>
    <view v-if="answer.facts?.length" class="knowledge-facts"><view v-for="fact in answer.facts" :key="fact.label" class="fact-row"><view><text>{{fact.label}}</text><view class="fact-basis">{{fact.basis}}</view></view><view class="fact-value" :class="{unknown:fact.value===null}"><text>{{fact.value===null?'未知':fact.value}}</text><text v-if="fact.value!==null" class="fact-unit">{{fact.unit}}</text></view></view></view>
    <view class="knowledge-notice">{{answer.notice}}</view>
    <view v-if="answer.evidence?.length" class="source-toggle" @click="expanded=!expanded">{{expanded?'收起依据':'查看依据'}} · {{answer.evidence?.length}} 条 <text>{{expanded?'−':'＋'}}</text></view>
    <view v-if="expanded" class="source-list">
      <view v-for="source in answer.evidence" :key="source.evidence_id" class="source-card">
        <view class="source-kind">{{source.kind==='product_rule'?'App 产品规则':'文献 / 一般知识'}}</view>
        <view class="source-explanation">{{source.text}}</view>
        <view class="source-title">{{source.title}}</view>
        <view class="source-meta">{{source.institution}} · {{source.published||'发布日期未标明'}} · {{source.version}}</view>
        <view class="source-meta">位置：{{source.location}}</view>
        <view class="source-scope">适用范围：{{source.scope}}</view>
        <view class="source-meta">许可：{{source.license}} · 复核 {{source.reviewed_on}}</view>
        <view class="source-meta">{{source.attribution}}</view>
        <view v-if="source.source_url" class="source-link" @click="openSource(source.source_url)">查看原始来源 ↗</view>
        <view v-if="source.source_url" class="source-url" @click="copySource(source.source_url)">{{source.source_url}}</view>
        <view v-if="source.license_url" class="source-link permission-link" @click="openSource(source.license_url)">查看使用许可 ↗</view>
      </view>
    </view>
  </view>
</template>
<style scoped>
.knowledge-card{padding:28rpx;margin:18rpx 0}.knowledge-heading{display:flex;align-items:center;justify-content:space-between;font-size: var(--font-card);font-weight:600}.evidence-tag{font-size: var(--font-aux);font-weight:400;background:var(--sage-soft);color:var(--sage);border-radius:var(--radius-sm);padding:6rpx 14rpx}.knowledge-conclusion{font-size: var(--font-card);line-height:1.65;margin-top:22rpx;color:var(--ink)}.knowledge-facts{margin-top:18rpx;padding:0 18rpx;border-radius:var(--radius-md);background:var(--canvas)}.fact-row{display:flex;justify-content:space-between;align-items:center;gap:16rpx;padding:18rpx 0;border-bottom:1rpx solid var(--line);font-size:25rpx}.fact-row:last-child{border:0}.fact-basis{font-size: var(--font-aux);color:var(--ink-soft);margin-top:5rpx}.fact-value{display:flex;align-items:baseline;white-space:nowrap;font-weight:600}.fact-unit{margin-left:8px;font-size: var(--font-aux);font-weight:400;color:var(--ink-soft)}.unknown{color:var(--warning)}.knowledge-notice{font-size: var(--font-aux);color:var(--ink-soft);line-height:1.65;margin-top:20rpx}.source-toggle{display:flex;justify-content:space-between;padding-top:22rpx;margin-top:20rpx;border-top:1rpx solid var(--line);font-size: var(--font-body);color:var(--sage)}.source-card{padding:24rpx 0;border-top:1rpx solid var(--line);margin-top:18rpx}.source-kind{font-size: var(--font-aux);color:var(--sage)}.source-explanation{font-size: var(--font-body);line-height:1.8;margin:14rpx 0 20rpx}.source-title{font-size: var(--font-body);font-weight:600;line-height:1.5;overflow-wrap:anywhere}.source-meta,.source-scope{font-size: var(--font-aux);line-height:1.65;color:var(--ink-soft);margin-top:10rpx;overflow-wrap:anywhere}.source-scope{color:var(--ink)}.source-link{font-size: var(--font-body);color:var(--sage);margin-top:16rpx}.source-url{font-size: var(--font-aux);color:var(--ink-soft);word-break:break-all;margin-top:8rpx}.permission-link{font-size:21rpx}
</style>
