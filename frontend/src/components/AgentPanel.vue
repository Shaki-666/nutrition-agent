<script setup lang="ts">
import { onMounted,ref,watch,nextTick,getCurrentInstance } from 'vue'
import ShakiHead from './ShakiHead.vue'
import CaptureReview from './CaptureReview.vue'
import AgentCards from './AgentCards.vue'
import KnowledgeCard from './KnowledgeCard.vue'
import RemainingCard from './RemainingCard.vue'
import PlanningCard from './PlanningCard.vue'
import { useAgentStore } from '../stores/agent'
const agent=useAgentStore()
const scrollTop=ref(0),instance=getCurrentInstance()
watch(()=>agent.scrollVersion,async()=>{await nextTick();if(!agent.result?.planning){scrollTop.value=agent.scrollVersion*100000;return}setTimeout(()=>{uni.createSelectorQuery().in(instance?.proxy).select('#planning-focus').boundingClientRect().select('.conversation-body').boundingClientRect().exec((rects:any[])=>{if(rects[0]&&rects[1])scrollTop.value=Math.max(0,rects[0].top-rects[1].top)})},80)},{immediate:true})
const props=withDefaults(defineProps<{adjustPosition?:boolean}>(),{adjustPosition:true})
const suggestions=['今天晚餐吃什么？','用我的食材库安排一顿晚餐。','帮我安排一顿20元以内的高蛋白午餐。','我今天还差多少营养？','今天早餐吃了两个鸡蛋和一盒牛奶。']
onMounted(()=>agent.restore())
function submit(event?:{detail?:{value?:string}}){void agent.send(event?.detail?.value??agent.text)}
</script>
<template>
  <view class="agent-panel">
    <scroll-view class="agent-scroll" scroll-y :scroll-top="scrollTop" :scroll-with-animation="false">
      <view class="conversation-body">
        <view v-if="!agent.result" class="panel-intro"><text>说一句话，记录饮食或了解营养</text><view class="muted">记录需要确认；知识回答可以展开查看依据。</view></view>
        <view v-if="!agent.result" class="prompt-list"><view v-for="suggestion in suggestions" :key="suggestion" class="prompt-chip" @click="!agent.busy&&(agent.text=suggestion)">{{suggestion}}</view></view>
        <view v-for="(message,index) in agent.messages" :key="index" class="message-row" :class="message.role"><ShakiHead v-if="message.role==='shaki'" :size="58"/><view class="bubble">{{message.text}}</view></view>
        <view v-if="agent.busy" class="card status-card loading" role="status"><view class="status-dot"/>{{agent.loadingText}}</view>
        <view v-if="agent.error&&agent.retryDraft&&!agent.busy" class="card status-card"><text class="link" @click="agent.send()">重试这条消息</text></view>
        <KnowledgeCard v-if="agent.result?.knowledge" :answer="agent.result.knowledge" :request-id="agent.result.request_id"/>
        <view id="planning-focus"><PlanningCard/></view>
        <RemainingCard v-if="agent.result?.remaining" :data="agent.result.remaining" :compact="!!agent.result.planning"/>
        <AgentCards v-if="!agent.result?.knowledge"/><CaptureReview/>
        <view class="conversation-note">卡片可以取消。关闭对话、切换页面或重启不会自动提交。</view>
      </view>
    </scroll-view>
    <view v-if="agent.error" class="composer-error" role="alert">{{agent.error}}</view>
    <view class="agent-composer"><input v-model="agent.text" class="chat-input" :disabled="agent.busy" maxlength="500" confirm-type="send" :adjust-position="props.adjustPosition" :cursor-spacing="24" placeholder="告诉 Shaki，你想做什么…" @confirm="submit"/><button class="send-button" :disabled="agent.busy||!agent.text.trim()" @click="submit()">↑</button></view>
  </view>
</template>
<style scoped>
.composer-error{padding:12rpx 28rpx;background:var(--coffee-soft);color:#735b48;font-size: var(--font-aux);line-height:1.5;flex-shrink:0}
.agent-panel{height:100%;min-height:0;display:flex;flex-direction:column}.agent-scroll{flex:1;height:0;min-height:0}.conversation-body{padding:8rpx 28rpx 24rpx}.panel-intro{font-size: var(--font-body);line-height:1.8;padding:20rpx 22rpx;background:var(--blush-soft);border-radius:22rpx}.demo-note{font-size: var(--font-aux);color:#916949;margin-top:10rpx}.prompt-list{margin:20rpx 0}.prompt-chip{font-size: var(--font-aux);padding:15rpx 18rpx}.message-row{display:flex;align-items:flex-start;gap:10rpx;margin:22rpx 0}.message-row.user{justify-content:flex-end}.bubble{max-width:85%;padding:20rpx 24rpx;border-radius:var(--radius-md);background:white;font-size: var(--font-body);line-height:1.65;white-space:pre-wrap}.user .bubble{background:var(--sage-soft);border-bottom-right-radius:8rpx}.shaki .bubble{border-top-left-radius:8rpx}.conversation-note{font-size: var(--font-aux);color:var(--ink-soft);text-align:center;line-height:1.7;margin:24rpx 0}.agent-composer{display:flex;align-items:center;gap:14rpx;flex-shrink:0;border-top:1px solid var(--line);padding:18rpx 28rpx;background:var(--canvas)}.chat-input{min-width:0;flex:1;height:84rpx;padding:0 18rpx;border-radius:var(--radius-md);background:white;font-size:26rpx}.send-button{width:var(--button-height);height:var(--button-height);line-height:var(--button-height);font-size: var(--font-card);background:#4f6250;color:white;border-radius:50%;padding:0;margin:0;flex-shrink:0}.send-button[disabled]{background:#d7d6d0;color:#999}
</style>
