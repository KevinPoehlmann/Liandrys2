<template>
  <div class="flex items-start gap-3 p-3 rounded border border-red-300 bg-red-50 text-red-900 dark:border-red-700 dark:bg-red-950 dark:text-red-100">
    <div class="flex-grow min-w-0">
      <div class="font-semibold">{{ error.title }}</div>
      <div v-if="error.hint" class="text-sm">{{ error.hint }}</div>
      <div class="text-xs mt-1 break-words opacity-80">
        {{ error.detail }}
        <span v-if="error.errorId" class="ml-1 font-mono">(error id {{ error.errorId }})</span>
      </div>
    </div>
    <button v-if="closable" class="text-lg leading-none px-1 hover:opacity-70" title="Dismiss" @click="emit('close')">×</button>
  </div>
</template>

<script setup lang="ts">
import type { ShownError } from '@/utils/errors'

withDefaults(defineProps<{ error: ShownError, closable?: boolean }>(), { closable: true })
const emit = defineEmits<{ close: [] }>()
</script>
