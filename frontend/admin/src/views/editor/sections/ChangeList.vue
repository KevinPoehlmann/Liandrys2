<template>
  <ul class="list-disc pl-5 bg-amber-50 border border-amber-300 rounded p-2 space-y-1">
    <li v-for="(change, index) in changes" :key="index">
      {{ change.text }}
      <span class="text-xs text-gray-500">({{ change.source }}{{ change.hotfix ? ', hotfix' : '' }})</span>
      <ul v-if="change.details?.length" class="list-[circle] pl-5">
        <li v-for="detail in change.details" :key="detail">{{ detail }}</li>
      </ul>
    </li>
  </ul>
</template>

<script setup lang="ts">
import type { PatchChange } from '@/utils/patchHistory'

defineProps<{ changes: PatchChange[] }>()
</script>
