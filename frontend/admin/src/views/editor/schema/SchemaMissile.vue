<template>
  <select :value="modelValue" class="w-full px-2 py-1 border rounded text-sm" :class="unknown && 'text-red-700'"
          @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)">
    <!-- A stored missile this patch lacks stays visible; the simulation would stop on it. -->
    <option v-if="unknown" :value="modelValue">
      {{ modelValue === '' ? '— pick a missile —' : `${modelValue} (not in this patch's data)` }}
    </option>
    <option v-for="choice in editor.missiles.value" :key="choice.name" :value="choice.name">{{ choice.label }}</option>
  </select>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { useEditor } from './context'

// The champion's missile whose flight (speed, acceleration, fixed time) the loader keeps current.
const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const editor = useEditor()
const unknown = computed(() => !editor.missiles.value.some(choice => choice.name === props.modelValue))
</script>
