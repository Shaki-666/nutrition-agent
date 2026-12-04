<script setup lang="ts">
import { computed } from 'vue'

type ShakiState = 'default' | 'happy' | 'thinking' | 'reminder' | 'empty' | 'encourage' | 'ai'
const props = withDefaults(defineProps<{ state?: ShakiState; size?: number; alt?: string }>(), {
  state: 'default', size: 160, alt: 'Shaki 小猪助手',
})
const sources: Record<ShakiState, string> = {
  default: '/static/shaki/a-flat-v3210/default.svg', happy: '/static/shaki/a-flat-v3210/happy.svg',
  thinking: '/static/shaki/a-flat-v3210/thinking.svg', reminder: '/static/shaki/a-flat-v3210/reminder.svg',
  empty: '/static/shaki/a-flat-v3210/default.svg', encourage: '/static/shaki/a-flat-v3210/happy.svg',
  ai: '/static/shaki/a-flat-v3210/default.svg',
}
const source = computed(() => sources[props.state])
</script>

<template><image class="shaki-head" :src="source" mode="aspectFit" :style="{ width: `${size}rpx`, height: `${size}rpx` }" :aria-label="alt" /></template>

<style scoped>.shaki-head { display: block; flex: none; }</style>
