<template>
  <!-- mousedown.prevent keeps the focus (and the cursor) in the formula field. -->
  <button type="button" :disabled="!editor.target.value" :title="`${reference} = ${value.formula}`"
          class="px-1.5 py-0.5 rounded border bg-white text-xs font-mono enabled:hover:bg-blue-50 enabled:hover:border-blue-400
                 disabled:text-gray-500"
          @mousedown.prevent @click="editor.target.value?.insert(insertion)">
    {{ value.name }}
  </button>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { referenceTo } from '@/utils/named'
import type { NamedValue } from '@/utils/named'
import { useEditor } from './context'

const props = defineProps<{ value: NamedValue, from: string | null }>()
const editor = useEditor()
// The prefix depends on the field that receives it, which may sit in another container's form.
const reference = computed(() => referenceTo(props.value, props.from))
const insertion = computed(() => referenceTo(props.value, editor.target.value?.from ?? null))
</script>
