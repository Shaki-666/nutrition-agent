<script setup lang="ts">defineProps<{ title: string; action?: string }>(); defineEmits<{ action: [] }>()</script>
<template><view class="section-head"><view class="section-title">{{ title }}</view><view v-if="action" class="section-link" @click="$emit('action')">{{ action }}</view><slot name="aside" /></view></template>
