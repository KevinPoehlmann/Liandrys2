<template>
  <details v-if="own.length || others.length" open class="border rounded bg-gray-50">
    <summary class="px-3 py-1 cursor-pointer text-sm font-medium">
      Named values
      <span class="font-normal text-gray-500">
        {{ editor.target.value ? '— click to insert into the selected formula' : '— click into a formula field first' }}
      </span>
    </summary>
    <div class="px-3 pb-2 space-y-1">
      <div v-if="own.length" class="flex flex-wrap gap-1">
        <NamedValueChip v-for="value in own" :key="value.name" :value="value" :from="from" />
      </div>
      <details v-for="group in others" :key="group.slot" class="text-sm">
        <summary class="cursor-pointer text-gray-600">{{ group.slot }}. ({{ group.values.length }})</summary>
        <div class="flex flex-wrap gap-1 pt-1">
          <NamedValueChip v-for="value in group.values" :key="value.name" :value="value" :from="from" />
        </div>
      </details>
    </div>
  </details>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { NamedValue } from '@/utils/named'
import { useEditor } from './context'
import NamedValueChip from './NamedValueChip.vue'

// `from` is the container of the tab in view: its own values come first, the other slots' grouped by prefix.
const props = defineProps<{ from: string | null }>()
const editor = useEditor()
const isOwn = (value: NamedValue) => value.slot === null || value.slot === props.from

const own = computed(() => editor.values.value.filter(isOwn))
const others = computed(() => {
  const groups = new Map<string, NamedValue[]>()
  for (const value of editor.values.value.filter(value => !isOwn(value))) {
    groups.set(value.slot!, [...groups.get(value.slot!) ?? [], value])
  }
  return [...groups].map(([slot, values]) => ({ slot, values }))
})
</script>
