<template>
  <div class="min-w-0">
    <input ref="input" :value="modelValue" :class="['w-full px-2 py-1 border rounded text-sm font-mono',
                                                    isTarget && 'ring-1 ring-blue-400']"
           spellcheck="false" @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
           @focus="editor.target.value = self" />
    <p v-for="value in used" :key="`${value.slot}.${value.name}`" class="text-xs text-gray-500 font-mono truncate"
       :title="value.formula">
      {{ referenceTo(value, from) }} = {{ shortFormula(value.formula) }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'

import { insertAt, referenceTo, shortFormula, usedValues } from '@/utils/named'
import { useEditor, useSlot } from './context'
import type { FormulaTarget } from './context'

const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const editor = useEditor()
const from = useSlot()
const input = ref<HTMLInputElement | null>(null)

const used = computed(() => usedValues(props.modelValue, editor.values.value, from))

// Stays the target after losing focus, so a click on a named value still reaches the field.
const self: FormulaTarget = { from, insert }
const isTarget = computed(() => editor.target.value === self)

async function insert(text: string) {
  const field = input.value
  const start = field?.selectionStart ?? props.modelValue.length
  const end = field?.selectionEnd ?? start
  const { value, caret } = insertAt(props.modelValue, start, end, text)
  emit('update:modelValue', value)
  await nextTick()  // the new value is rendered, which would put the caret at the end
  field?.focus()
  field?.setSelectionRange(caret, caret)
}

onBeforeUnmount(() => { if (isTarget.value) editor.target.value = null })
</script>
