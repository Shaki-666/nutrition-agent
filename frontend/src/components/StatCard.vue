<script setup lang="ts">defineProps<{ label: string; value: string; tone?: 'default'|'sage'|'coffee'|'blush'; unknown?: boolean }>()</script>
<template><view class="metric" :class="tone"><view class="metric-label">{{ label }}</view><view class="metric-value" :class="{ unknown }">{{ value }}</view></view></template>
