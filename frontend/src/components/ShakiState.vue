<script setup lang="ts">
import ShakiHead from './ShakiHead.vue'
withDefaults(defineProps<{ state?: 'default'|'happy'|'thinking'|'reminder'|'empty'|'encourage'|'ai'; title: string; note?: string; compact?: boolean }>(), { state: 'default', note: '', compact: false })
</script>
<template><view class="shaki-state" :class="{ compact }"><ShakiHead :state="state" :size="compact ? 116 : 180"/><view><view class="shaki-state-title">{{ title }}</view><view v-if="note" class="muted">{{ note }}</view></view></view></template>
<style scoped>.shaki-state{display:flex;align-items:center;justify-content:center;gap:18rpx;padding:28rpx}.shaki-state.compact{justify-content:flex-start;padding:12rpx 0}.shaki-state-title{font-size: var(--font-card);font-weight:740;margin-bottom:7rpx}</style>
