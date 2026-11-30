<template>
  <p class="leading-relaxed">
    <template v-for="(token, index) in tokens" :key="index">
      <br v-if="token.kind === 'break'" />
      <span v-else-if="token.kind === 'text'" :class="token.mark && MARK_CLASSES[token.mark]">{{ token.text }}</span>
      <span v-else-if="token.kind === 'unresolved'" class="font-mono text-xs text-gray-400">{{ token.text }}</span>
      <!-- mousedown.prevent keeps the cursor in the formula field, like a named value chip. -->
      <button v-else-if="valueOf(token.expression)" type="button" :disabled="!editor.target.value"
              :title="hover(token.expression)" @mousedown.prevent @click="insert(token.expression)"
              :class="['px-1 rounded bg-blue-50 border border-blue-200 font-mono text-xs enabled:hover:bg-blue-100',
                       token.mark && MARK_CLASSES[token.mark]]">{{ token.expression }}</button>
      <span v-else title="Not in the named values"
            class="px-1 rounded bg-gray-100 border border-dashed border-gray-300 font-mono text-xs text-gray-500">
        {{ token.expression }}
      </span>
    </template>
  </p>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { referenceTo } from '@/utils/named'
import { placeholderValue, tooltipTokens } from '@/utils/tooltip'
import type { Mark } from '@/utils/tooltip'
import { useEditor } from './context'

// `from` is the container the tooltip belongs to: its placeholders read its own values first.
const props = defineProps<{ text: string, from: string | null }>()
const editor = useEditor()

const MARK_CLASSES: Record<Mark, string> = {
  magic: 'text-blue-700',
  physical: 'text-orange-700',
  true: 'font-semibold text-gray-900',
  heal: 'text-green-700',
  shield: 'font-medium text-slate-500',
  status: 'text-purple-700',
  speed: 'text-teal-700',
  stat: 'text-cyan-700',
  keyword: 'font-semibold text-amber-800',
  name: 'font-semibold',
  note: 'italic text-gray-500',
  gold: 'text-yellow-700',
  danger: 'text-red-700',
}

const tokens = computed(() => tooltipTokens(props.text))
const valueOf = (expression: string) => placeholderValue(expression, editor.values.value, props.from)

function hover(expression: string): string {
  const value = valueOf(expression)!
  return `${referenceTo(value, props.from)} = ${value.formula}`
}

function insert(expression: string) {
  const target = editor.target.value
  const value = valueOf(expression)
  if (target && value) target.insert(referenceTo(value, target.from))
}
</script>
