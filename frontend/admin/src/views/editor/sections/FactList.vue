<template>
  <dl class="grid gap-x-4 gap-y-1 text-sm" :class="inline ? 'grid-flow-col auto-cols-max' : 'grid-cols-[auto_1fr]'">
    <template v-for="key in keys" :key="key">
      <dt :class="inline ? 'text-gray-500' : 'font-medium'">{{ labelFor(key) }}</dt>
      <dd :class="inline ? 'mr-3' : ''">{{ format(document[key]) }}</dd>
    </template>
  </dl>
</template>

<script setup lang="ts">
import { isObject, labelFor } from '@/utils/schema'
import type { Json, JsonObject } from '@/utils/schema'

// Loader-owned fields, read-only: the PUT keeps the stored values anyway (models/ownership.py).
defineProps<{ document: JsonObject, keys: string[], inline?: boolean }>()

function format(value: Json | undefined): string {
  if (Array.isArray(value)) return value.length ? value.join(', ') : '—'
  if (isObject(value)) {
    const entries = Object.entries(value).filter(([, entry]) => entry !== null && entry !== false && entry !== '')
    return entries.length ? entries.map(([key, entry]) => `${key}: ${entry}`).join(', ') : '—'
  }
  return value === null || value === undefined || value === '' ? '—' : String(value)
}
</script>
