<script setup lang="ts">
import { onShow } from '@dcloudio/uni-app'
import AgentPanel from '../../components/AgentPanel.vue'
import ShakiHead from '../../components/ShakiHead.vue'
import { useAgentStore } from '../../stores/agent'
const agent=useAgentStore(),statusTop=uni.getSystemInfoSync().statusBarHeight||0
const back=()=>uni.navigateBack({fail:()=>uni.switchTab({url:'/pages/index/index'})})
onShow(()=>{agent.sheetOpen=false;void agent.restore()})
</script>
<template><view class="agent-page" :style="{paddingTop:`${statusTop}px`}"><view class="agent-heading"><view class="head-action" @click="back">‹</view><view style="flex:1"><view class="kicker">SHAKI · 智能入口</view><view class="agent-title">一起好好吃饭</view></view><ShakiHead :state="agent.busy?'thinking':'ai'" :size="84"/></view><view class="agent-page-body"><AgentPanel/></view></view></template>
<style scoped>.agent-page{height:100vh;display:flex;flex-direction:column;background:var(--canvas);padding-bottom:env(safe-area-inset-bottom)}.agent-heading{display:flex;align-items:center;gap:18rpx;padding:20rpx 28rpx;flex-shrink:0}.agent-title{font-size:var(--font-page);font-weight:700;margin-top:5rpx}.agent-page-body{flex:1;min-height:0;width:min(100%,860px);align-self:center}</style>
