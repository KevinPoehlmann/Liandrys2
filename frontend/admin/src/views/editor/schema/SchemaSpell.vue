<template>
  <select :value="modelValue" class="w-full px-2 py-1 border rounded text-sm" :class="unknown && 'text-red-700'"
          @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)">
    <!-- A stored spell this patch's raw data lacks stays visible; the save would reject it. -->
    <option v-if="unknown" :value="modelValue">
      {{ modelValue === '' ? '— pick a spell —' : `${modelValue} (not in this patch's data)` }}
    </option>
    <option v-for="choice in editor.spells.value" :key="choice.spell" :value="choice.spell">
      {{ choiceLabel(choice) }}
    </option>
  </select>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { choiceLabel } from '@/utils/extraAbility'
import { useEditor } from './context'

// The champion's CDragon spell whose name, tooltip and values the loader keeps current; they arrive with the save.
const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const editor = useEditor()
const unknown = computed(() => !editor.spells.value.some(choice => choice.spell === props.modelValue))
</script>
