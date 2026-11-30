<template>
  <div class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
    <div class="bg-white rounded-lg p-6 shadow-lg w-full max-w-3xl max-h-[85vh] flex flex-col">
      <h2 class="text-xl font-semibold mb-4">Confirm {{ changes.length }} change{{ changes.length === 1 ? '' : 's' }}</h2>

      <div v-if="changes.length" class="overflow-y-auto mb-4 divide-y text-sm">
        <div v-for="change in changes" :key="formatPath(change.path)" class="py-2">
          <p class="font-medium">{{ formatPath(change.path) }}</p>
          <div class="grid grid-cols-[auto_1fr] gap-x-2 font-mono text-xs">
            <span class="text-red-700">−</span>
            <pre class="whitespace-pre-wrap break-all bg-red-50 rounded px-1">{{ formatValue(change.before) }}</pre>
            <span class="text-green-700">+</span>
            <pre class="whitespace-pre-wrap break-all bg-green-50 rounded px-1">{{ formatValue(change.after) }}</pre>
          </div>
        </div>
      </div>
      <p v-else class="text-sm italic text-gray-600 mb-4">No changes to confirm.</p>

      <div class="flex justify-end gap-4">
        <button class="px-4 py-2 rounded bg-gray-300 hover:bg-gray-400" @click="emit('cancel')">Cancel</button>
        <button class="px-4 py-2 rounded bg-green-600 text-white hover:bg-green-700" @click="emit('confirm')">
          Confirm & Save
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { changesBetween, formatPath, formatValue } from '@/utils/diff'
import type { Json } from '@/utils/schema'

// The same diff as the form's change marks, one row per changed field.
const props = defineProps<{ current: Json, original: Json }>()
const emit = defineEmits<{ confirm: [], cancel: [] }>()
const changes = computed(() => changesBetween(props.original, props.current))
</script>
