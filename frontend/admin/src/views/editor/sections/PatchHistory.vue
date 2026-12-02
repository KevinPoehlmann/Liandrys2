<template>
  <section class="space-y-1">
    <h3 class="font-semibold text-amber-800">
      Not validated since {{ history.patches[0]!.patch }}: build these changes in too
    </h3>
    <div v-for="entry in earlierPatches(history)" :key="entry.patch">
      <h4 class="text-xs font-semibold uppercase text-gray-500">Patch {{ entry.patch }}</h4>
      <ChangeList v-if="entry.changes.length" :changes="entry.changes" />
      <p v-else class="text-gray-500">No changes recorded.</p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { earlierPatches } from '@/utils/patchHistory'
import type { SlotHistory } from '@/utils/patchHistory'
import ChangeList from './ChangeList.vue'

defineProps<{ history: SlotHistory }>()
</script>
