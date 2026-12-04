<script setup lang="ts">
import ShakiHead from './ShakiHead.vue'

defineEmits<{ pantry: []; shaki: [] }>()
</script>

<template>
  <view class="feature-entrances">
    <button class="feature-entry pantry-entry" @click="$emit('pantry')">
      <view class="entry-icon pantry-icon"><image src="/static/icons/pantry.svg" mode="aspectFit" aria-label="食材" /></view>
      <view class="entry-title">个人食材库</view>
      <view class="entry-note">管理我的食材</view>
    </button>
    <button class="feature-entry shaki-entry" @click="$emit('shaki')">
      <view class="entry-icon"><ShakiHead state="ai" :size="64" /></view>
      <view class="entry-title">Shaki 助手</view>
      <view class="entry-note">记录 · 分析 · 规划</view>
    </button>
  </view>
</template>

<style scoped>
.feature-entrances { display: flex; margin: 16px 0; }
.feature-entry { flex: 1; min-width: 0; margin: 0; padding: 16px; border: 1px solid var(--line); border-radius: 20px; background: var(--surface); color: var(--ink); text-align: left; line-height: 1.4; box-shadow: var(--shadow-card); }
.feature-entry + .feature-entry { margin-left: 12px; }
.feature-entry::after { border: 0; }
.feature-entry:active { background: var(--blush-soft); }
.entry-icon { display: flex; align-items: center; width: 32px; height: 32px; margin-bottom: 14px; }
.entry-icon image { display: block; width: 32px; height: 32px; }
.entry-icon :deep(.shaki-head) { width: 32px !important; height: 32px !important; }
.entry-title { font-size: 20px; font-weight: 700; line-height: 28px; white-space: nowrap; }
.shaki-entry .entry-title { letter-spacing: -.5px; }
.entry-note { margin-top: 8px; color: var(--ink-soft); font-size: 13px; line-height: 18px; white-space: nowrap; }
</style>
