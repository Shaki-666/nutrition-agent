<script setup lang="ts">
import type { PersonalTargetRead } from '../../types/api'
defineProps<{targets:PersonalTargetRead}>()
</script>
<template><view v-if="targets.extra_carbohydrate_g" class="personal-target-note">含已确认的个人调整：每日额外碳水 {{targets.extra_carbohydrate_g}}g / {{targets.extra_energy_kcal}}kcal。v1基础公式不变。</view></template>
<style scoped>.personal-target-note{font-size:13px;line-height:1.6;color:var(--ink-soft);margin:12px 0}</style>
